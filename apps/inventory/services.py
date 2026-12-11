"""Serviços transacionais de estoque.

Todas as operações usam `select_for_update` (no PostgreSQL) e referências únicas
para garantir que um mesmo pedido nunca desconte estoque duas vezes.
"""

from decimal import Decimal, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.core.utils import money

from .models import Ingredient, StockMovement, StockReservation

ZERO = Decimal("0.000")


def q3(value) -> Decimal:
    """Normaliza quantidades para 3 casas decimais (kg, g, unidades)."""

    return Decimal(value or 0).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


@transaction.atomic
def adjust_stock(ingredient_id: int, delta, movement_type: str, *, reason="", reference="",
                 user=None, order=None, unit_cost=None, movement_date=None):
    """Ajusta o estoque físico e registra a movimentação.

    Se `reference` já existir, a operação é considerada concluída e não repete.
    """
    if reference and StockMovement.objects.filter(reference=reference).exists():
        return None

    ingredient = Ingredient.objects.select_for_update().get(pk=ingredient_id)
    delta = q3(delta)
    new_quantity = q3(ingredient.quantity + delta)
    if new_quantity < 0:
        raise ValidationError(
            f"Estoque insuficiente para {ingredient.name}: saldo {ingredient.quantity} {ingredient.unit}."
        )

    ingredient.quantity = new_quantity
    update_fields = ["quantity", "updated_at"]
    if unit_cost is not None:
        ingredient.unit_cost = money(unit_cost)
        update_fields.append("unit_cost")
    ingredient.save(update_fields=update_fields)

    return StockMovement.objects.create(
        ingredient=ingredient,
        type=movement_type,
        date=movement_date or timezone.localdate(),
        quantity=abs(delta),
        unit_cost=ingredient.unit_cost,
        balance_after=new_quantity,
        reference=reference,
        reason=reason,
        order=order,
        user=user,
    )


def stock_shortages_for_product(product, quantity: int = 1) -> list[str]:
    """Itens de estoque insuficientes para produzir ``quantity`` unidades."""
    recipe = getattr(product, "recipe", None)
    if not recipe or not recipe.is_active:
        return []
    shortages = []
    for item in recipe.items.select_related("ingredient"):
        needed = q3(Decimal(quantity) * item.quantity / (recipe.yield_quantity or 1))
        if item.ingredient.available_quantity < needed:
            shortages.append(
                f"{item.ingredient.name}: necessário {needed} {item.ingredient.unit}, "
                f"disponível {item.ingredient.available_quantity}"
            )
    return shortages


@transaction.atomic
def reserve_order(order, user=None) -> int:
    """Reserva os ingredientes das receitas dos itens do pedido.

    Retorna a quantidade de reservas criadas. Chamadas repetidas não duplicam.
    """
    created = 0
    items = list(order.items.select_related("product__recipe"))
    for item in items:
        recipe = getattr(item.product, "recipe", None) if item.product else None
        if not recipe or not recipe.is_active:
            continue
        yield_qty = Decimal(recipe.yield_quantity or 1)

        for recipe_item in recipe.items.select_related("ingredient"):
            needed = q3(Decimal(item.quantity) * recipe_item.quantity / yield_qty)
            if needed <= 0:
                continue
            reference = (
                f"order:{order.pk}:item:{item.pk}:ing:{recipe_item.ingredient_id}:reserve"
            )
            if StockReservation.objects.filter(reference=reference).exists():
                continue

            ingredient = Ingredient.objects.select_for_update().get(pk=recipe_item.ingredient_id)
            available = ingredient.quantity - ingredient.reserved_quantity
            if available < needed:
                raise ValidationError(
                    f"Estoque insuficiente para {ingredient.name}: "
                    f"disponível {available} {ingredient.unit}, necessário {needed}."
                )

            StockReservation.objects.create(
                order=order,
                ingredient=ingredient,
                quantity=needed,
                reference=reference,
            )
            StockMovement.objects.create(
                ingredient=ingredient,
                type=StockMovement.TYPE_RESERVATION,
                quantity=needed,
                unit_cost=ingredient.unit_cost,
                balance_after=ingredient.quantity,
                reference=f"{reference}:movement",
                reason=f"Reserva para pedido {order.number}",
                order=order,
                user=user,
            )
            created += 1
    return created


@transaction.atomic
def consume_order(order, user=None) -> int:
    """Consome as reservas do pedido (baixa física do estoque)."""
    consumed = 0
    reservations = list(
        order.reservations.select_related("ingredient")
        .filter(state=StockReservation.STATE_RESERVED)
    )
    for reservation in reservations:
        reference = f"{reservation.reference}:consume"
        if StockMovement.objects.filter(reference=reference).exists():
            reservation.state = StockReservation.STATE_CONSUMED
            reservation.save(update_fields=["state", "updated_at"])
            continue

        ingredient = Ingredient.objects.select_for_update().get(pk=reservation.ingredient_id)
        if ingredient.quantity < reservation.quantity:
            raise ValidationError(
                f"Estoque insuficiente para consumir {ingredient.name}: "
                f"saldo {ingredient.quantity} {ingredient.unit}."
            )
        ingredient.quantity = q3(ingredient.quantity - reservation.quantity)
        ingredient.save(update_fields=["quantity", "updated_at"])

        StockMovement.objects.create(
            ingredient=ingredient,
            type=StockMovement.TYPE_CONSUMPTION,
            quantity=reservation.quantity,
            unit_cost=ingredient.unit_cost,
            balance_after=ingredient.quantity,
            reference=reference,
            reason=f"Produção do pedido {order.number}",
            order=order,
            user=user,
        )
        reservation.state = StockReservation.STATE_CONSUMED
        reservation.save(update_fields=["state", "updated_at"])
        consumed += 1
    return consumed


@transaction.atomic
def release_order(order, user=None) -> int:
    """Cancela reservas e reverte consumos de um pedido cancelado."""
    affected = 0
    reservations = list(
        order.reservations.select_related("ingredient").filter(
            state__in=[StockReservation.STATE_RESERVED, StockReservation.STATE_CONSUMED]
        )
    )
    for reservation in reservations:
        if reservation.state == StockReservation.STATE_RESERVED:
            reference = f"{reservation.reference}:release"
            if not StockMovement.objects.filter(reference=reference).exists():
                ingredient = Ingredient.objects.select_for_update().get(pk=reservation.ingredient_id)
                StockMovement.objects.create(
                    ingredient=ingredient,
                    type=StockMovement.TYPE_RELEASE,
                    quantity=reservation.quantity,
                    unit_cost=ingredient.unit_cost,
                    balance_after=ingredient.quantity,
                    reference=reference,
                    reason=f"Reserva liberada — pedido {order.number} cancelado",
                    order=order,
                    user=user,
                )
            reservation.state = StockReservation.STATE_RELEASED
            reservation.save(update_fields=["state", "updated_at"])
            affected += 1
        else:  # consumido → devolver ao estoque
            reference = f"{reservation.reference}:reverse"
            if not StockMovement.objects.filter(reference=reference).exists():
                ingredient = Ingredient.objects.select_for_update().get(pk=reservation.ingredient_id)
                ingredient.quantity = q3(ingredient.quantity + reservation.quantity)
                ingredient.save(update_fields=["quantity", "updated_at"])
                StockMovement.objects.create(
                    ingredient=ingredient,
                    type=StockMovement.TYPE_REVERSAL,
                    quantity=reservation.quantity,
                    unit_cost=ingredient.unit_cost,
                    balance_after=ingredient.quantity,
                    reference=reference,
                    reason=f"Reversão por cancelamento — pedido {order.number}",
                    order=order,
                    user=user,
                )
            reservation.state = StockReservation.STATE_REVERSED
            reservation.save(update_fields=["state", "updated_at"])
            affected += 1
    return affected


def order_production_cost(order) -> Decimal:
    """Custo estimado de produção dos itens do pedido, segundo as receitas."""
    total = Decimal("0.00")
    for item in order.items.select_related("product__recipe"):
        recipe = getattr(item.product, "recipe", None) if item.product else None
        if recipe and recipe.is_active:
            total += recipe.cost_per_unit * item.quantity
    return total.quantize(Decimal("0.01"))
