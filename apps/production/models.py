"""Agenda de produção, capacidade e tarefas por pedido."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel


class ProductionDay(TimeStampedModel):
    date = models.DateField(_("data"), unique=True)
    capacity = models.PositiveIntegerField(_("capacidade de pedidos"), default=10)
    is_blocked = models.BooleanField(_("data bloqueada"), default=False)
    notes = models.TextField(_("observações"), blank=True)

    class Meta:
        verbose_name = _("dia de produção")
        verbose_name_plural = _("dias de produção")
        ordering = ["date"]

    def __str__(self) -> str:
        return self.date.strftime("%d/%m/%Y")

    @property
    def scheduled_count(self) -> int:
        return self.tasks.count()

    @property
    def remaining_capacity(self) -> int:
        return max(0, self.capacity - self.scheduled_count)


class ProductionSlot(TimeStampedModel):
    day = models.ForeignKey(ProductionDay, on_delete=models.CASCADE, related_name="slots",
                            verbose_name=_("dia"))
    time = models.TimeField(_("horário"))
    capacity = models.PositiveIntegerField(_("capacidade"), default=1)
    is_active = models.BooleanField(_("ativo"), default=True)

    class Meta:
        verbose_name = _("horário de produção")
        verbose_name_plural = _("horários de produção")
        ordering = ["day", "time"]
        constraints = [
            models.UniqueConstraint(fields=["day", "time"], name="uniq_production_slot")
        ]

    def __str__(self) -> str:
        return f"{self.day} — {self.time:%H:%M}"

    @property
    def scheduled_count(self) -> int:
        return self.tasks.count()

    @property
    def remaining_capacity(self) -> int:
        return max(0, self.capacity - self.scheduled_count)


class ProductionTask(TimeStampedModel):
    STATUS_PENDING = "pending"
    STATUS_IN_PROGRESS = "in_progress"
    STATUS_DONE = "done"

    STATUS_CHOICES = [
        (STATUS_PENDING, _("Aguardando")),
        (STATUS_IN_PROGRESS, _("Em produção")),
        (STATUS_DONE, _("Concluído")),
    ]

    order = models.ForeignKey("orders.Order", on_delete=models.CASCADE, related_name="production_tasks",
                              verbose_name=_("pedido"))
    order_item = models.ForeignKey("orders.OrderItem", on_delete=models.CASCADE, null=True, blank=True,
                                   related_name="production_tasks", verbose_name=_("item do pedido"))
    product = models.ForeignKey("catalog.Product", on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="production_tasks", verbose_name=_("produto"))
    day = models.ForeignKey(ProductionDay, on_delete=models.PROTECT, related_name="tasks",
                            verbose_name=_("dia"))
    slot = models.ForeignKey(ProductionSlot, on_delete=models.SET_NULL, null=True, blank=True,
                             related_name="tasks", verbose_name=_("horário"))
    quantity = models.PositiveIntegerField(_("quantidade"), default=1)
    status = models.CharField(_("status"), max_length=12, choices=STATUS_CHOICES,
                              default=STATUS_PENDING)
    reference = models.CharField(_("referência"), max_length=160, unique=True)
    notes = models.TextField(_("observações"), blank=True)

    class Meta:
        verbose_name = _("tarefa de produção")
        verbose_name_plural = _("tarefas de produção")
        ordering = ["day", "slot__time", "created_at"]

    def __str__(self) -> str:
        return f"{self.day} — {self.product.name if self.product else 'Produto'} × {self.quantity}"
