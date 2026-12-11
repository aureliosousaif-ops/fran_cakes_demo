"""Módulo financeiro: categorias, despesas, entradas, contas e recorrências."""

from decimal import Decimal

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel


class FinanceCategory(TimeStampedModel):
    TYPE_INCOME = "income"
    TYPE_EXPENSE = "expense"

    TYPE_CHOICES = [
        (TYPE_INCOME, _("Entrada")),
        (TYPE_EXPENSE, _("Despesa")),
    ]

    name = models.CharField(_("nome"), max_length=100)
    type = models.CharField(_("tipo"), max_length=8, choices=TYPE_CHOICES)
    is_active = models.BooleanField(_("ativo"), default=True)

    class Meta:
        verbose_name = _("categoria financeira")
        verbose_name_plural = _("categorias financeiras")
        ordering = ["type", "name"]
        constraints = [
            models.UniqueConstraint(fields=["name", "type"], name="uniq_finance_category")
        ]

    def __str__(self) -> str:
        return self.name


class FinanceSettings(models.Model):
    """Configuração única: saldo inicial e dados de referência."""

    opening_balance = models.DecimalField(
        _("saldo inicial"), max_digits=14, decimal_places=2, default=Decimal("0.00")
    )
    opening_balance_date = models.DateField(
        _("data do saldo inicial"), default=timezone.localdate, blank=True
    )

    class Meta:
        verbose_name = _("configuração financeira")
        verbose_name_plural = _("configuração financeira")

    def __str__(self) -> str:
        return "Configuração financeira"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class Expense(TimeStampedModel):
    description = models.CharField(_("descrição"), max_length=180)
    category = models.ForeignKey(FinanceCategory, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="expenses", verbose_name=_("categoria"))
    amount = models.DecimalField(_("valor"), max_digits=12, decimal_places=2)
    date = models.DateField(_("data"), default=timezone.localdate)
    due_date = models.DateField(_("vencimento"), blank=True, null=True)
    is_paid = models.BooleanField(_("pago"), default=True)
    paid_at = models.DateField(_("data do pagamento"), blank=True, null=True)
    supplier = models.CharField(_("fornecedor"), max_length=120, blank=True)
    payment_method = models.CharField(_("forma de pagamento"), max_length=40, blank=True)
    reference = models.CharField(_("referência"), max_length=120, blank=True)
    notes = models.TextField(_("observações"), blank=True)

    class Meta:
        verbose_name = _("despesa")
        verbose_name_plural = _("despesas")
        ordering = ["-date", "-created_at"]

    def __str__(self) -> str:
        return self.description


class OtherIncome(TimeStampedModel):
    description = models.CharField(_("descrição"), max_length=180)
    category = models.ForeignKey(FinanceCategory, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="incomes", verbose_name=_("categoria"))
    amount = models.DecimalField(_("valor"), max_digits=12, decimal_places=2)
    date = models.DateField(_("data"), default=timezone.localdate)
    is_received = models.BooleanField(_("recebido"), default=True)
    received_at = models.DateField(_("data do recebimento"), blank=True, null=True)
    reference = models.CharField(_("referência"), max_length=120, blank=True)
    notes = models.TextField(_("observações"), blank=True)

    class Meta:
        verbose_name = _("outra entrada")
        verbose_name_plural = _("outras entradas")
        ordering = ["-date", "-created_at"]

    def __str__(self) -> str:
        return self.description


class AccountPayable(TimeStampedModel):
    STATUS_OPEN = "open"
    STATUS_PAID = "paid"
    STATUS_CANCELED = "canceled"

    STATUS_CHOICES = [
        (STATUS_OPEN, _("Em aberto")),
        (STATUS_PAID, _("Paga")),
        (STATUS_CANCELED, _("Cancelada")),
    ]

    description = models.CharField(_("descrição"), max_length=180)
    supplier = models.CharField(_("fornecedor"), max_length=120, blank=True)
    amount = models.DecimalField(_("valor"), max_digits=12, decimal_places=2)
    due_date = models.DateField(_("vencimento"))
    status = models.CharField(_("status"), max_length=10, choices=STATUS_CHOICES,
                              default=STATUS_OPEN)
    paid_at = models.DateField(_("paga em"), blank=True, null=True)
    expense = models.ForeignKey(Expense, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="payables", verbose_name=_("despesa"))
    notes = models.TextField(_("observações"), blank=True)

    class Meta:
        verbose_name = _("conta a pagar")
        verbose_name_plural = _("contas a pagar")
        ordering = ["due_date"]

    def __str__(self) -> str:
        return self.description


class AccountReceivable(TimeStampedModel):
    STATUS_OPEN = "open"
    STATUS_RECEIVED = "received"
    STATUS_CANCELED = "canceled"

    STATUS_CHOICES = [
        (STATUS_OPEN, _("Em aberto")),
        (STATUS_RECEIVED, _("Recebida")),
        (STATUS_CANCELED, _("Cancelada")),
    ]

    description = models.CharField(_("descrição"), max_length=180)
    customer_name = models.CharField(_("cliente"), max_length=150, blank=True)
    amount = models.DecimalField(_("valor"), max_digits=12, decimal_places=2)
    due_date = models.DateField(_("vencimento"))
    status = models.CharField(_("status"), max_length=10, choices=STATUS_CHOICES,
                              default=STATUS_OPEN)
    received_at = models.DateField(_("recebida em"), blank=True, null=True)
    order = models.ForeignKey("orders.Order", on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="receivables", verbose_name=_("pedido"))
    notes = models.TextField(_("observações"), blank=True)

    class Meta:
        verbose_name = _("conta a receber")
        verbose_name_plural = _("contas a receber")
        ordering = ["due_date"]

    def __str__(self) -> str:
        return self.description


class RecurringExpense(TimeStampedModel):
    FREQUENCY_WEEKLY = "weekly"
    FREQUENCY_MONTHLY = "monthly"
    FREQUENCY_YEARLY = "yearly"

    FREQUENCY_CHOICES = [
        (FREQUENCY_WEEKLY, _("Semanal")),
        (FREQUENCY_MONTHLY, _("Mensal")),
        (FREQUENCY_YEARLY, _("Anual")),
    ]

    description = models.CharField(_("descrição"), max_length=180)
    category = models.ForeignKey(FinanceCategory, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="recurring", verbose_name=_("categoria"))
    amount = models.DecimalField(_("valor"), max_digits=12, decimal_places=2)
    frequency = models.CharField(_("frequência"), max_length=8, choices=FREQUENCY_CHOICES,
                                 default=FREQUENCY_MONTHLY)
    next_due_date = models.DateField(_("próximo vencimento"))
    is_active = models.BooleanField(_("ativo"), default=True)
    last_generated = models.DateField(_("última geração"), blank=True, null=True)

    class Meta:
        verbose_name = _("despesa recorrente")
        verbose_name_plural = _("despesas recorrentes")
        ordering = ["next_due_date"]

    def __str__(self) -> str:
        return self.description
