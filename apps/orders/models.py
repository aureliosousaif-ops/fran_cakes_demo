"""Pedidos, cupons e configuração de entrega.

Todos os valores são recalculados no backend no momento da finalização.
Nenhum status de pagamento é presumido pelo retorno do navegador.
"""

import uuid
from datetime import date, datetime, timezone as dt_timezone
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import SoftDeleteModel, TimeStampedModel
from apps.core.utils import money


class ShippingConfig(models.Model):
    """Configuração única de entrega/retirada, editável pelo painel."""

    pickup_enabled = models.BooleanField(_("permitir retirada"), default=True)
    delivery_enabled = models.BooleanField(_("permitir entrega"), default=True)
    delivery_fee = models.DecimalField(
        _("taxa de entrega"), max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    free_delivery_above = models.DecimalField(
        _("entrega grátis acima de"), max_digits=10, decimal_places=2,
        default=Decimal("0.00"),
        help_text=_("Zero desativa esta regra."),
    )
    pickup_instructions = models.TextField(_("instruções para retirada"), blank=True)
    delivery_instructions = models.TextField(_("instruções para entrega"), blank=True)

    class Meta:
        verbose_name = _("configuração de entrega")
        verbose_name_plural = _("configuração de entrega")

    def __str__(self) -> str:
        return "Configuração de entrega"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def fee_for(self, subtotal: Decimal) -> Decimal:
        if not self.delivery_enabled:
            return money(0)
        if self.free_delivery_above > 0 and subtotal >= self.free_delivery_above:
            return money(0)
        return money(self.delivery_fee)


class Coupon(TimeStampedModel):
    TYPE_PERCENT = "percent"
    TYPE_FIXED = "fixed"

    TYPE_CHOICES = [
        (TYPE_PERCENT, _("Percentual")),
        (TYPE_FIXED, _("Valor fixo")),
    ]

    code = models.CharField(_("código"), max_length=30, unique=True)
    customer = models.ForeignKey(
        "customers.Customer",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="coupons",
        verbose_name=_("cliente"),
        help_text=_("Quando preenchido, o cupom só pode ser usado por este cliente."),
    )
    type = models.CharField(_("tipo"), max_length=10, choices=TYPE_CHOICES, default=TYPE_FIXED)
    value = models.DecimalField(_("valor"), max_digits=10, decimal_places=2)
    min_purchase = models.DecimalField(
        _("compra mínima"), max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    max_uses = models.PositiveIntegerField(_("limite de usos"), default=0,
                                           help_text=_("Zero = ilimitado."))
    used_count = models.PositiveIntegerField(_("usos"), default=0, editable=False)
    valid_from = models.DateField(_("válido de"), blank=True, null=True)
    valid_until = models.DateField(_("válido até"), blank=True, null=True)
    is_active = models.BooleanField(_("ativo"), default=True)
    eligible_products = models.ManyToManyField(
        "catalog.Product", blank=True, related_name="coupons",
        verbose_name=_("produtos elegíveis"),
        help_text=_("Vazio = todos os produtos."),
    )
    eligible_categories = models.ManyToManyField(
        "catalog.Category", blank=True, related_name="coupons",
        verbose_name=_("categorias elegíveis"),
        help_text=_("Vazio = todas as categorias."),
    )

    class Meta:
        verbose_name = _("cupom")
        verbose_name_plural = _("cupons")

    def __str__(self) -> str:
        return self.code

    def save(self, *args, **kwargs):
        self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    def discount_for(self, subtotal: Decimal, items=None):
        """Retorna ``(desconto, erro)``. Nunca altera o próprio cupom.

        ``items`` é uma lista de dicts com ``product_id`` e ``line_total``.
        Quando há produtos/categorias elegíveis, apenas esses itens entram na base.
        """
        today = timezone.localdate()
        if not self.is_active:
            return money(0), "Este cupom não está ativo."
        if self.valid_from and today < self.valid_from:
            return money(0), "Este cupom ainda não está válido."
        if self.valid_until and today > self.valid_until:
            return money(0), "Este cupom expirou."
        if self.max_uses and self.used_count >= self.max_uses:
            return money(0), "Este cupom atingiu o limite de usos."
        base = subtotal
        product_ids = set(self.eligible_products.values_list("id", flat=True))
        category_ids = set(self.eligible_categories.values_list("id", flat=True))

        if product_ids or category_ids:
            if not items:
                return money(0), "Não foi possível validar os produtos elegíveis deste cupom."
            from apps.catalog.models import Product

            categories_by_product = dict(
                Product.objects.filter(
                    id__in=[item.get("product_id") for item in items]
                ).values_list("id", "category_id")
            )
            base = money(sum(
                (
                    Decimal(item.get("line_total") or 0)
                    for item in items
                    if item.get("product_id") in product_ids
                    or categories_by_product.get(item.get("product_id")) in category_ids
                ),
                Decimal("0.00"),
            ))

        if base < self.min_purchase:
            return money(0), f"Compra mínima de R$ {self.min_purchase} para este cupom."

        if base <= 0:
            return money(0), "Nenhum produto elegível para este cupom no carrinho."

        if self.type == self.TYPE_PERCENT:
            discount = money(base * self.value / Decimal("100"))
        else:
            discount = money(self.value)

        if discount > base:
            discount = money(base)
        return discount, None


class Order(SoftDeleteModel, TimeStampedModel):
    STATUS_RECEIVED = "received"
    STATUS_AWAITING_PAYMENT = "awaiting_payment"
    STATUS_AWAITING_QUOTE = "awaiting_quote"
    STATUS_CONFIRMED = "confirmed"
    STATUS_IN_PRODUCTION = "in_production"
    STATUS_READY = "ready"
    STATUS_OUT_FOR_DELIVERY = "out_for_delivery"
    STATUS_COMPLETED = "completed"
    STATUS_CANCELED = "canceled"

    STATUS_CHOICES = [
        (STATUS_RECEIVED, _("Recebido")),
        (STATUS_AWAITING_PAYMENT, _("Aguardando pagamento")),
        (STATUS_AWAITING_QUOTE, _("Aguardando orçamento")),
        (STATUS_CONFIRMED, _("Confirmado")),
        (STATUS_IN_PRODUCTION, _("Em produção")),
        (STATUS_READY, _("Pronto")),
        (STATUS_OUT_FOR_DELIVERY, _("Saiu para entrega")),
        (STATUS_COMPLETED, _("Concluído")),
        (STATUS_CANCELED, _("Cancelado")),
    ]

    PAYMENT_PIX = "pix"
    PAYMENT_CARD = "card"
    PAYMENT_CASH = "cash"
    PAYMENT_QUOTE = "quote"
    PAYMENT_CHOICES = [
        (PAYMENT_PIX, _("PIX")),
        (PAYMENT_CARD, _("Cartão")),
        (PAYMENT_CASH, _("Dinheiro na retirada")),
        (PAYMENT_QUOTE, _("Aguardando orçamento")),
    ]

    DELIVERY_PICKUP = "pickup"
    DELIVERY_DELIVERY = "delivery"
    DELIVERY_CHOICES = [
        (DELIVERY_PICKUP, _("Retirada")),
        (DELIVERY_DELIVERY, _("Entrega")),
    ]

    customer = models.ForeignKey(
        "customers.Customer", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="orders", verbose_name=_("cliente"),
    )
    whatsapp_conversation = models.ForeignKey(
        "whatsapp.Conversation", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="orders", verbose_name=_("conversa do WhatsApp"),
    )
    SOURCE_WEBSITE = "website"
    SOURCE_WHATSAPP = "whatsapp"
    SOURCE_ADMIN = "admin"
    SOURCE_CHOICES = [
        (SOURCE_WEBSITE, _("Site")),
        (SOURCE_WHATSAPP, _("WhatsApp")),
        (SOURCE_ADMIN, _("Painel")),
    ]

    number = models.CharField(_("número"), max_length=30, unique=True)
    source = models.CharField(_("origem"), max_length=10, choices=SOURCE_CHOICES,
                              default=SOURCE_WEBSITE)
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    status = models.CharField(_("status"), max_length=25, choices=STATUS_CHOICES,
                              default=STATUS_RECEIVED)

    customer_name = models.CharField(_("nome do cliente"), max_length=150)
    email = models.EmailField(_("e-mail"))
    phone = models.CharField(_("telefone"), max_length=20)

    delivery_mode = models.CharField(_("modalidade"), max_length=10,
                                     choices=DELIVERY_CHOICES, default=DELIVERY_PICKUP)
    cep = models.CharField(_("CEP"), max_length=9, blank=True)
    address = models.CharField(_("endereço"), max_length=220, blank=True)
    complement = models.CharField(_("complemento"), max_length=120, blank=True)
    city = models.CharField(_("cidade"), max_length=100, blank=True)
    state = models.CharField(_("estado"), max_length=2, blank=True)

    desired_date = models.DateField(_("data desejada"), blank=True, null=True)
    desired_time = models.CharField(_("horário desejado"), max_length=30, blank=True)
    notes = models.TextField(_("observações"), blank=True)
    lgpd_accepted = models.BooleanField(_("aceitou a política de privacidade"), default=False)

    payment_method = models.CharField(_("forma de pagamento"), max_length=12,
                                      choices=PAYMENT_CHOICES, default=PAYMENT_PIX)
    paid_at = models.DateTimeField(_("pagamento confirmado em"), blank=True, null=True)
    coupon = models.ForeignKey(Coupon, on_delete=models.SET_NULL, null=True, blank=True,
                               related_name="orders", verbose_name=_("cupom"))
    coupon_code = models.CharField(_("código do cupom"), max_length=30, blank=True)

    subtotal = models.DecimalField(_("subtotal"), max_digits=12, decimal_places=2, default=0)
    discount = models.DecimalField(_("desconto"), max_digits=12, decimal_places=2, default=0)
    delivery_fee = models.DecimalField(_("taxa de entrega"), max_digits=12, decimal_places=2,
                                       default=0)
    total = models.DecimalField(_("total"), max_digits=12, decimal_places=2, default=0)

    class Meta:
        verbose_name = _("pedido")
        verbose_name_plural = _("pedidos")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"], name="idx_order_status_date"),
            models.Index(fields=["desired_date"], name="idx_order_desired_date"),
            models.Index(fields=["email"], name="idx_order_email"),
        ]

    def __str__(self) -> str:
        return self.number

    @property
    def item_count(self) -> int:
        return sum(item.quantity for item in self.items.all())

    @staticmethod
    def generate_number() -> str:
        now = timezone.localtime()
        return f"FM-{now:%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"


class OrderItem(TimeStampedModel):
    """Snapshot do item: preços e opções ficam registrados no pedido."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items",
                              verbose_name=_("pedido"))
    product = models.ForeignKey(
        "catalog.Product", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="order_items", verbose_name=_("produto"),
    )
    product_name = models.CharField(_("nome do produto"), max_length=150)
    product_slug = models.SlugField(_("slug do produto"), max_length=170, blank=True)
    image = models.CharField(_("imagem"), max_length=300, blank=True)
    options = models.JSONField(_("opções escolhidas"), default=list, blank=True)
    custom_text = models.CharField(_("texto personalizado"), max_length=120, blank=True)
    desired_date = models.DateField(_("data desejada"), blank=True, null=True)
    notes = models.TextField(_("observações"), blank=True)
    requires_quote = models.BooleanField(_("requer orçamento"), default=False)
    quantity = models.PositiveIntegerField(_("quantidade"), default=1)
    unit_price = models.DecimalField(_("preço unitário"), max_digits=12, decimal_places=2)
    line_total = models.DecimalField(_("total do item"), max_digits=12, decimal_places=2)

    class Meta:
        verbose_name = _("item do pedido")
        verbose_name_plural = _("itens do pedido")
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.product_name} × {self.quantity}"

    @property
    def options_display(self) -> str:
        return " · ".join(f"{o['group_name']}: {o['name']}" for o in self.options)
