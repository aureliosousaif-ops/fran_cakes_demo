"""Modelos da área do cliente: endereços, favoritos, pontos e consentimentos."""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.catalog.models import Product
from apps.core.models import TimeStampedModel
from apps.orders.models import Order


class Address(TimeStampedModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="addresses"
    )
    label = models.CharField(_("identificação"), max_length=40)
    recipient = models.CharField(_("destinatário"), max_length=120)
    phone = models.CharField(_("telefone"), max_length=20)
    cep = models.CharField(_("CEP"), max_length=9, blank=True)
    address = models.CharField(_("endereço"), max_length=200)
    complement = models.CharField(_("complemento"), max_length=120, blank=True)
    city = models.CharField(_("cidade"), max_length=80)
    state = models.CharField(_("UF"), max_length=2)
    is_default = models.BooleanField(_("endereço padrão"), default=False)

    class Meta:
        verbose_name = _("endereço do cliente")
        verbose_name_plural = _("endereços dos clientes")
        ordering = ["-is_default", "-created_at"]

    def __str__(self) -> str:
        return f"{self.label} — {self.city}/{self.state}"


class Favorite(TimeStampedModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="favorites"
    )
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="favorited_by"
    )

    class Meta:
        verbose_name = _("favorito")
        verbose_name_plural = _("favoritos")
        constraints = [models.UniqueConstraint(fields=["user", "product"], name="uniq_favorite_user_product")]

    def __str__(self) -> str:
        return f"{self.user.email} → {self.product.name}"


class LoyaltyAccount(TimeStampedModel):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="loyalty"
    )
    points = models.PositiveIntegerField(_("pontos disponíveis"), default=0)
    lifetime_points = models.PositiveIntegerField(_("pontos acumulados"), default=0)

    class Meta:
        verbose_name = _("conta de fidelidade")
        verbose_name_plural = _("contas de fidelidade")

    def __str__(self) -> str:
        return f"{self.user.email}: {self.points} pontos"


class LoyaltyTransaction(TimeStampedModel):
    account = models.ForeignKey(
        LoyaltyAccount, on_delete=models.CASCADE, related_name="transactions"
    )
    points = models.IntegerField(_("pontos"))
    reason = models.CharField(_("motivo"), max_length=120)
    order = models.ForeignKey(
        Order, on_delete=models.SET_NULL, null=True, blank=True, related_name="loyalty_transactions"
    )

    class Meta:
        verbose_name = _("movimentação de pontos")
        verbose_name_plural = _("movimentações de pontos")
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["order", "reason"],
                name="uniq_loyalty_transaction_order_reason",
                condition=Q(order__isnull=False),
            )
        ]

    def __str__(self) -> str:
        return f"{self.reason}: {self.points}"


class Reward(TimeStampedModel):
    """Recompensa configurável do programa de fidelidade."""

    name = models.CharField(_("nome"), max_length=120)
    description = models.TextField(_("descrição"), blank=True)
    points_cost = models.PositiveIntegerField(_("custo em pontos"))
    is_active = models.BooleanField(_("ativo"), default=True)
    position = models.PositiveIntegerField(_("ordem"), default=0)

    class Meta:
        verbose_name = _("recompensa")
        verbose_name_plural = _("recompensas")
        ordering = ["position", "name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.points_cost} pontos)"


class Redemption(TimeStampedModel):
    STATUS_PENDING = "pending"
    STATUS_APPROVED = "approved"
    STATUS_USED = "used"
    STATUS_CANCELED = "canceled"
    STATUS_CHOICES = [
        (STATUS_PENDING, _("Pendente")),
        (STATUS_APPROVED, _("Aprovado")),
        (STATUS_USED, _("Utilizado")),
        (STATUS_CANCELED, _("Cancelado")),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="redemptions"
    )
    reward = models.ForeignKey(
        Reward, on_delete=models.PROTECT, related_name="redemptions", verbose_name=_("recompensa")
    )
    points_cost = models.PositiveIntegerField(_("pontos utilizados"))
    status = models.CharField(_("status"), max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    notes = models.TextField(_("observações"), blank=True)

    class Meta:
        verbose_name = _("resgate")
        verbose_name_plural = _("resgates")
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.user.email} — {self.reward.name}"


class Consent(TimeStampedModel):
    """Registro granular de consentimento (LGPD)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="consents"
    )
    kind = models.CharField(_("tipo"), max_length=40)
    accepted = models.BooleanField(_("aceito"), default=False)
    accepted_at = models.DateTimeField(_("aceito em"), null=True, blank=True)

    class Meta:
        verbose_name = _("consentimento")
        verbose_name_plural = _("consentimentos")
        constraints = [models.UniqueConstraint(fields=["user", "kind"], name="uniq_consent_user_kind")]

    def __str__(self) -> str:
        return f"{self.user.email} — {self.kind}: {'sim' if self.accepted else 'não'}"
