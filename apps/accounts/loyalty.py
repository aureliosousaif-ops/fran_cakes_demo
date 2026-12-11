"""Regras de fidelidade — pontuação, estorno e resgate (sem duplicidade)."""

from decimal import Decimal, ROUND_FLOOR

from django.db import transaction
from django.db.models import F

from apps.core.models import AppSetting
from apps.orders.models import Order

from .models import LoyaltyAccount, LoyaltyTransaction, Redemption, Reward

POINTS_REASON_PURCHASE = "compra"
POINTS_REASON_CANCEL = "cancelamento"
ELIGIBLE_STATUSES = {
    Order.STATUS_RECEIVED,
    Order.STATUS_CONFIRMED,
    Order.STATUS_IN_PRODUCTION,
    Order.STATUS_READY,
    Order.STATUS_OUT_FOR_DELIVERY,
    Order.STATUS_COMPLETED,
}


def points_rate() -> Decimal:
    """Pontos por R$ 10,00 — configurável em AppSetting."""
    try:
        return Decimal(str(AppSetting.get("loyalty_points_per_10_reais", "1")))
    except Exception:
        return Decimal("1")


def points_for_total(total: Decimal) -> int:
    rate = points_rate()
    points = (Decimal(total or 0) / Decimal("10") * rate).quantize(Decimal("1"), rounding=ROUND_FLOOR)
    return max(0, int(points))


def _eligible(order: Order) -> bool:
    if order.status == Order.STATUS_CANCELED:
        return False
    return order.status in ELIGIBLE_STATUSES or order.paid_at is not None


def _account_for_order(order: Order):
    customer = getattr(order, "customer", None)
    if not customer or not customer.user_id:
        return None
    account, _ = LoyaltyAccount.objects.get_or_create(user=customer.user)
    return account


@transaction.atomic
def award_points_for_order(order: Order) -> tuple[bool, int]:
    """Pontua uma compra elegível. Idempotente por pedido.

    Clientes sem conta não acumulam pontos (não há onde exibi-los).
    """
    if not _eligible(order):
        return False, 0
    account = _account_for_order(order)
    if not account:
        return False, 0

    _, created = LoyaltyTransaction.objects.get_or_create(
        order=order,
        reason=POINTS_REASON_PURCHASE,
        defaults={"points": points_for_total(order.total), "account": account},
    )
    if not created:
        return False, 0

    points = LoyaltyTransaction.objects.get(order=order, reason=POINTS_REASON_PURCHASE).points
    LoyaltyAccount.objects.filter(pk=account.pk).update(
        points=F("points") + points,
        lifetime_points=F("lifetime_points") + points,
    )
    return True, points


@transaction.atomic
def revoke_points_for_order(order: Order) -> tuple[bool, int]:
    """Estorna os pontos de um pedido cancelado. Idempotente."""
    account = _account_for_order(order)
    if not account:
        return False, 0
    earned = LoyaltyTransaction.objects.filter(
        order=order, reason=POINTS_REASON_PURCHASE
    ).first()
    if not earned:
        return False, 0

    _, created = LoyaltyTransaction.objects.get_or_create(
        order=order,
        reason=POINTS_REASON_CANCEL,
        defaults={"points": -earned.points, "account": account},
    )
    if not created:
        return False, 0

    locked = LoyaltyAccount.objects.select_for_update().get(pk=account.pk)
    locked.points = max(0, locked.points - earned.points)
    locked.save(update_fields=["points"])
    return True, earned.points


@transaction.atomic
def redeem_reward(user, reward: Reward) -> tuple[bool, str, object]:
    """Resgata uma recompensa, debitando pontos com bloqueio otimista."""
    if not reward.is_active:
        return False, "Recompensa indisponível.", None
    account = LoyaltyAccount.objects.select_for_update().filter(user=user).first()
    if not account or account.points < reward.points_cost:
        return False, "Pontos insuficientes.", None

    account.points -= reward.points_cost
    account.save(update_fields=["points"])
    redemption = Redemption.objects.create(
        user=user, reward=reward, points_cost=reward.points_cost
    )
    LoyaltyTransaction.objects.create(
        account=account,
        points=-reward.points_cost,
        reason=f"resgate: {reward.name}",
    )
    return True, "Resgate realizado!", redemption
