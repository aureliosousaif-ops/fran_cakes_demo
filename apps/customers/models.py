"""Clientes da doceria (histórico e dados de contato)."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel


class Customer(TimeStampedModel):
    user = models.OneToOneField(
        "core.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="customer_profile",
        verbose_name=_("conta do cliente"),
    )
    name = models.CharField(_("nome"), max_length=150)
    email = models.EmailField(_("e-mail"), unique=True)
    phone = models.CharField(_("telefone"), max_length=20, blank=True)
    cep = models.CharField(_("CEP"), max_length=9, blank=True)
    address = models.CharField(_("endereço"), max_length=220, blank=True)
    complement = models.CharField(_("complemento"), max_length=120, blank=True)
    city = models.CharField(_("cidade"), max_length=100, blank=True)
    state = models.CharField(_("estado"), max_length=2, blank=True)
    notes = models.TextField(_("observações"), blank=True)
    accepts_marketing = models.BooleanField(_("aceita comunicações"), default=False)

    class Meta:
        verbose_name = _("cliente")
        verbose_name_plural = _("clientes")
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} <{self.email}>"

    @property
    def total_orders(self) -> int:
        return self.orders.count()

    @property
    def total_spent(self):
        from django.db.models import Sum

        return self.orders.exclude(status="canceled").aggregate(Sum("total"))["total__sum"] or 0
