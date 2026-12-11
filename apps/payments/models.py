"""Transações e eventos de webhook do provedor de pagamento."""

from decimal import Decimal

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel


class PaymentTransaction(TimeStampedModel):
    PROVIDER_MERCADOPAGO = "mercadopago"

    PROVIDER_CHOICES = [(PROVIDER_MERCADOPAGO, "Mercado Pago")]

    STATUS_PENDING = "pending"
    STATUS_APPROVED = "approved"
    STATUS_REJECTED = "rejected"
    STATUS_CANCELED = "canceled"
    STATUS_REFUNDED = "refunded"

    STATUS_CHOICES = [
        (STATUS_PENDING, _("Pendente")),
        (STATUS_APPROVED, _("Aprovado")),
        (STATUS_REJECTED, _("Rejeitado")),
        (STATUS_CANCELED, _("Cancelado")),
        (STATUS_REFUNDED, _("Estornado")),
    ]

    order = models.ForeignKey("orders.Order", on_delete=models.CASCADE,
                              related_name="payment_transactions", verbose_name=_("pedido"))
    provider = models.CharField(_("provedor"), max_length=20, choices=PROVIDER_CHOICES,
                                default=PROVIDER_MERCADOPAGO)
    payment_id = models.CharField(_("id do pagamento"), max_length=60, blank=True, db_index=True)
    preference_id = models.CharField(_("id da preferência"), max_length=80, blank=True)
    payment_type = models.CharField(_("tipo"), max_length=20, blank=True)
    status = models.CharField(_("status"), max_length=12, choices=STATUS_CHOICES,
                              default=STATUS_PENDING)
    amount = models.DecimalField(_("valor"), max_digits=12, decimal_places=2)
    currency = models.CharField(_("moeda"), max_length=3, default="BRL")

    pix_qr_code = models.TextField(_("código PIX copia e cola"), blank=True)
    pix_qr_code_base64 = models.TextField(_("QR code PIX em base64"), blank=True)
    pix_expires_at = models.DateTimeField(_("expiração do PIX"), blank=True, null=True)
    checkout_url = models.URLField(_("url de checkout"), blank=True)

    confirmed_at = models.DateTimeField(_("confirmado em"), blank=True, null=True)
    refunded_amount = models.DecimalField(
        _("valor estornado"), max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    webhook_event_id = models.CharField(_("evento do webhook"), max_length=80, blank=True)
    refund_references = models.JSONField(_("referências de estorno"), default=list, blank=True)
    raw_payload = models.JSONField(_("resposta bruta"), default=dict, blank=True)
    notes = models.TextField(_("observações"), blank=True)

    class Meta:
        verbose_name = _("transação de pagamento")
        verbose_name_plural = _("transações de pagamento")
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "payment_id"],
                name="uniq_payment_provider_id",
                condition=~models.Q(payment_id=""),
            )
        ]

    def __str__(self) -> str:
        return f"{self.provider} #{self.payment_id or self.pk} — {self.get_status_display()}"

    @property
    def is_confirmed(self) -> bool:
        return self.status == self.STATUS_APPROVED


class RefundRecord(TimeStampedModel):
    """Idempotência de estorno entre processos (UniqueConstraint no banco)."""

    STATUS_PENDING = "pending"
    STATUS_SUCCESS = "success"
    STATUS_FAILED = "failed"
    STATUS_UNCERTAIN = "uncertain"

    STATUS_CHOICES = [
        (STATUS_PENDING, _("Pendente")),
        (STATUS_SUCCESS, _("Concluído")),
        (STATUS_FAILED, _("Falhou")),
        (STATUS_UNCERTAIN, _("Resultado incerto — requer conciliação")),
    ]

    transaction = models.ForeignKey(
        PaymentTransaction, on_delete=models.CASCADE, related_name="refund_records",
        verbose_name=_("transação"),
    )
    reference = models.CharField(_("referência"), max_length=80, unique=True)
    amount = models.DecimalField(_("valor"), max_digits=12, decimal_places=2)
    status = models.CharField(_("status"), max_length=10, choices=STATUS_CHOICES,
                              default=STATUS_PENDING)
    provider_id = models.CharField(_("id do estorno no provedor"), max_length=60,
                                   blank=True, default="")

    class Meta:
        verbose_name = _("registro de estorno")
        verbose_name_plural = _("registros de estorno")
        ordering = ["-created_at"]
        constraints = [
            # Guarda entre processos: só uma operação pendente por pagamento.
            models.UniqueConstraint(
                fields=["transaction"],
                condition=models.Q(status="pending"),
                name="uniq_pending_refund_per_transaction",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.reference} — {self.amount}"


class WebhookEvent(TimeStampedModel):
    STATUS_RECEIVED = "received"
    STATUS_PROCESSED = "processed"
    STATUS_IGNORED = "ignored"
    STATUS_FAILED = "failed"

    STATUS_CHOICES = [
        (STATUS_RECEIVED, _("Recebido")),
        (STATUS_PROCESSED, _("Processado")),
        (STATUS_IGNORED, _("Ignorado")),
        (STATUS_FAILED, _("Falhou")),
    ]

    provider = models.CharField(_("provedor"), max_length=20, default="mercadopago")
    event_id = models.CharField(_("id do evento"), max_length=120, unique=True)
    topic = models.CharField(_("tópico"), max_length=60, blank=True)
    action = models.CharField(_("ação"), max_length=60, blank=True)
    signature_valid = models.BooleanField(_("assinatura válida"), default=False)
    status = models.CharField(_("status"), max_length=12, choices=STATUS_CHOICES,
                              default=STATUS_RECEIVED)
    processed_at = models.DateTimeField(_("processado em"), blank=True, null=True)
    error = models.TextField(_("erro"), blank=True)
    payload = models.JSONField(_("payload"), default=dict, blank=True)

    class Meta:
        verbose_name = _("evento de webhook")
        verbose_name_plural = _("eventos de webhook")
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.event_id} — {self.get_status_display()}"
