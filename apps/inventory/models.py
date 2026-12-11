"""Estoque, receitas e movimentações.

Regras centrais:
- `quantity` é o estoque físico; `reserved_quantity` é derivado das reservas ativas.
- Toda movimentação possui uma `reference` única, garantindo idempotência.
- Reserva, consumo e reversão são operações transacionais (ver `services.py`).
"""

from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q, Sum
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel


class Ingredient(TimeStampedModel):
    CATEGORY_FLOUR = "flour"
    CATEGORY_SUGAR = "sugar"
    CATEGORY_FAT = "fat"
    CATEGORY_EGG = "egg"
    CATEGORY_DAIRY = "dairy"
    CATEGORY_CHOCOLATE = "chocolate"
    CATEGORY_FRUIT = "fruit"
    CATEGORY_PACKAGING = "packaging"
    CATEGORY_OTHER = "other"

    CATEGORY_CHOICES = [
        (CATEGORY_FLOUR, _("Farinhas")),
        (CATEGORY_SUGAR, _("Açúcares")),
        (CATEGORY_FAT, _("Gorduras")),
        (CATEGORY_EGG, _("Ovos")),
        (CATEGORY_DAIRY, _("Laticínios")),
        (CATEGORY_CHOCOLATE, _("Chocolates")),
        (CATEGORY_FRUIT, _("Frutas")),
        (CATEGORY_PACKAGING, _("Embalagens")),
        (CATEGORY_OTHER, _("Outros")),
    ]

    UNIT_G = "g"
    UNIT_KG = "kg"
    UNIT_ML = "ml"
    UNIT_L = "l"
    UNIT_UNIT = "un"
    UNIT_BOX = "cx"
    UNIT_CHOICES = [
        (UNIT_G, _("gramas")),
        (UNIT_KG, _("quilogramas")),
        (UNIT_ML, _("mililitros")),
        (UNIT_L, _("litros")),
        (UNIT_UNIT, _("unidades")),
        (UNIT_BOX, _("caixas")),
    ]

    name = models.CharField(_("nome"), max_length=120)
    slug = models.SlugField(_("slug"), max_length=140, unique=True)
    category = models.CharField(_("categoria"), max_length=20, choices=CATEGORY_CHOICES,
                                default=CATEGORY_OTHER)
    unit = models.CharField(_("unidade"), max_length=4, choices=UNIT_CHOICES, default=UNIT_G)
    quantity = models.DecimalField(
        _("quantidade disponível"), max_digits=12, decimal_places=3,
        default=Decimal("0.000"), validators=[MinValueValidator(Decimal("0"))],
    )
    min_quantity = models.DecimalField(
        _("estoque mínimo"), max_digits=12, decimal_places=3,
        default=Decimal("0.000"), validators=[MinValueValidator(Decimal("0"))],
    )
    unit_cost = models.DecimalField(_("custo unitário"), max_digits=10, decimal_places=2,
                                    default=Decimal("0.00"))
    supplier = models.CharField(_("fornecedor"), max_length=120, blank=True)
    expiry_date = models.DateField(_("validade"), blank=True, null=True)
    is_active = models.BooleanField(_("ativo"), default=True)

    class Meta:
        verbose_name = _("ingrediente")
        verbose_name_plural = _("ingredientes")
        ordering = ["name"]
        indexes = [models.Index(fields=["is_active", "name"], name="idx_ing_active_name")]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gte=0), name="check_ingredient_quantity_nonnegative"
            ),
            models.CheckConstraint(
                condition=Q(min_quantity__gte=0), name="check_ingredient_min_nonnegative"
            ),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def reserved_quantity(self) -> Decimal:
        total = self.reservations.filter(state=StockReservation.STATE_RESERVED).aggregate(
            Sum("quantity")
        )["quantity__sum"]
        return total or Decimal("0.000")

    @property
    def available_quantity(self) -> Decimal:
        return self.quantity - self.reserved_quantity

    @property
    def is_low_stock(self) -> bool:
        return self.available_quantity <= self.min_quantity

    @property
    def stock_value(self) -> Decimal:
        return self.quantity * self.unit_cost


class StockMovement(TimeStampedModel):
    TYPE_IN = "in"
    TYPE_OUT = "out"
    TYPE_ADJUSTMENT = "adjustment"
    TYPE_LOSS = "loss"
    TYPE_WASTE = "waste"
    TYPE_RESERVATION = "reservation"
    TYPE_RELEASE = "release"
    TYPE_CONSUMPTION = "consumption"
    TYPE_REVERSAL = "reversal"

    TYPE_CHOICES = [
        (TYPE_IN, _("Entrada")),
        (TYPE_OUT, _("Saída")),
        (TYPE_ADJUSTMENT, _("Ajuste")),
        (TYPE_LOSS, _("Perda")),
        (TYPE_WASTE, _("Desperdício")),
        (TYPE_RESERVATION, _("Reserva")),
        (TYPE_RELEASE, _("Liberação")),
        (TYPE_CONSUMPTION, _("Consumo de produção")),
        (TYPE_REVERSAL, _("Reversão")),
    ]

    ingredient = models.ForeignKey(Ingredient, on_delete=models.PROTECT, related_name="movements",
                                   verbose_name=_("ingrediente"))
    type = models.CharField(_("tipo"), max_length=14, choices=TYPE_CHOICES)
    date = models.DateField(_("data da movimentação"), default=timezone.localdate)
    quantity = models.DecimalField(_("quantidade"), max_digits=12, decimal_places=3)
    unit_cost = models.DecimalField(_("custo unitário"), max_digits=10, decimal_places=2,
                                    default=Decimal("0.00"))
    balance_after = models.DecimalField(_("saldo após"), max_digits=12, decimal_places=3,
                                        default=Decimal("0.000"))
    reference = models.CharField(_("referência"), max_length=160, blank=True)
    reason = models.CharField(_("motivo"), max_length=240, blank=True)
    order = models.ForeignKey("orders.Order", on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="stock_movements", verbose_name=_("pedido"))
    user = models.ForeignKey("core.User", on_delete=models.SET_NULL, null=True, blank=True,
                             verbose_name=_("usuário"))

    class Meta:
        verbose_name = _("movimentação de estoque")
        verbose_name_plural = _("movimentações de estoque")
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["reference"],
                name="uniq_stock_movement_reference",
                condition=~Q(reference=""),
            )
        ]

    def __str__(self) -> str:
        return f"{self.get_type_display()} — {self.ingredient.name} ({self.quantity})"


class Recipe(TimeStampedModel):
    product = models.OneToOneField("catalog.Product", on_delete=models.CASCADE,
                                   related_name="recipe", verbose_name=_("produto"))
    name = models.CharField(_("nome"), max_length=120, blank=True)
    yield_quantity = models.PositiveIntegerField(_("rendimento (unidades)"), default=1)
    labor_cost = models.DecimalField(_("custo de mão de obra"), max_digits=10, decimal_places=2,
                                     default=Decimal("0.00"))
    packaging_cost = models.DecimalField(_("custo de embalagem"), max_digits=10, decimal_places=2,
                                         default=Decimal("0.00"))
    notes = models.TextField(_("observações"), blank=True)
    is_active = models.BooleanField(_("ativo"), default=True)

    class Meta:
        verbose_name = _("receita")
        verbose_name_plural = _("receitas")

    def __str__(self) -> str:
        return self.name or f"Receita de {self.product.name}"

    @property
    def total_cost(self) -> Decimal:
        total = (
            sum(item.cost for item in self.items.all())
            + (self.labor_cost or Decimal("0.00"))
            + (self.packaging_cost or Decimal("0.00"))
        )
        return Decimal(total).quantize(Decimal("0.01"))

    @property
    def cost_per_unit(self) -> Decimal:
        if self.yield_quantity < 1:
            return self.total_cost
        return (self.total_cost / self.yield_quantity).quantize(Decimal("0.01"))


class RecipeIngredient(TimeStampedModel):
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name="items",
                               verbose_name=_("receita"))
    ingredient = models.ForeignKey(Ingredient, on_delete=models.PROTECT, related_name="recipe_items",
                                   verbose_name=_("ingrediente"))
    quantity = models.DecimalField(_("quantidade"), max_digits=12, decimal_places=3)
    notes = models.CharField(_("observações"), max_length=180, blank=True)

    class Meta:
        verbose_name = _("ingrediente da receita")
        verbose_name_plural = _("ingredientes da receita")
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(fields=["recipe", "ingredient"], name="uniq_recipe_ingredient")
        ]

    def __str__(self) -> str:
        return f"{self.ingredient.name} — {self.quantity} {self.ingredient.unit}"

    @property
    def cost(self) -> Decimal:
        return (self.quantity * self.ingredient.unit_cost).quantize(Decimal("0.01"))


class StockReservation(TimeStampedModel):
    STATE_RESERVED = "reserved"
    STATE_CONSUMED = "consumed"
    STATE_RELEASED = "released"
    STATE_REVERSED = "reversed"

    STATE_CHOICES = [
        (STATE_RESERVED, _("Reservado")),
        (STATE_CONSUMED, _("Consumido")),
        (STATE_RELEASED, _("Liberado")),
        (STATE_REVERSED, _("Revertido")),
    ]

    order = models.ForeignKey("orders.Order", on_delete=models.CASCADE, related_name="reservations",
                              verbose_name=_("pedido"))
    ingredient = models.ForeignKey(Ingredient, on_delete=models.PROTECT, related_name="reservations",
                                   verbose_name=_("ingrediente"))
    quantity = models.DecimalField(_("quantidade"), max_digits=12, decimal_places=3)
    state = models.CharField(_("estado"), max_length=10, choices=STATE_CHOICES,
                             default=STATE_RESERVED)
    reference = models.CharField(_("referência"), max_length=180)

    class Meta:
        verbose_name = _("reserva de estoque")
        verbose_name_plural = _("reservas de estoque")
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["reference"], name="uniq_stock_reservation_reference")
        ]

    def __str__(self) -> str:
        return f"{self.reference} — {self.ingredient.name}"
