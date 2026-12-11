"""Serviços da agenda de produção (capacidade, horários e tarefas)."""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.core.models import AppSetting

from .models import ProductionDay, ProductionSlot, ProductionTask

DEFAULT_CAPACITY = 10
DEFAULT_MIN_LEAD_DAYS = 2


def get_or_create_day(date):
    day, _ = ProductionDay.objects.get_or_create(date=date, defaults={"capacity": DEFAULT_CAPACITY})
    return day


def min_lead_days() -> int:
    """Antecedência mínima configurável (AppSetting `production_min_lead_days`)."""
    try:
        return max(0, int(AppSetting.get("production_min_lead_days", str(DEFAULT_MIN_LEAD_DAYS))))
    except (TypeError, ValueError):
        return DEFAULT_MIN_LEAD_DAYS


def validate_capacity_for_date(target_date, quantity=1) -> None:
    """Valida data, capacidade diária e disponibilidade de horário.

    Usada pelo checkout antes de criar o pedido e novamente ao agendar tarefas.
    """
    if not target_date:
        return
    quantity = max(1, int(quantity or 1))
    today = timezone.localdate()
    lead = min_lead_days()
    if target_date < today + timedelta(days=lead):
        raise ValidationError(
            f"A data desejada precisa ter pelo menos {lead} dia(s) de antecedência."
        )

    day = ProductionDay.objects.filter(date=target_date).first()
    if day and day.is_blocked:
        raise ValidationError("Não há atendimento nesta data.")
    remaining = day.remaining_capacity if day else DEFAULT_CAPACITY
    if remaining < quantity:
        raise ValidationError(
            f"Capacidade esgotada para {target_date:%d/%m/%Y}. "
            "Escolha outra data."
        )

    slots = list(ProductionSlot.objects.filter(day=day, is_active=True)) if day else []
    if slots and not any(slot.remaining_capacity >= quantity for slot in slots):
        raise ValidationError("Não há horário disponível nesta data.")


@transaction.atomic
def create_tasks_for_order(order):
    """Cria tarefas de produção com capacidade por dia e por horário (idempotente)."""
    created = 0
    base_date = order.desired_date or timezone.localdate() + timedelta(days=min_lead_days())
    quantity_total = sum(item.quantity for item in order.items.all())
    if order.desired_date:
        validate_capacity_for_date(order.desired_date, quantity_total)

    for item in order.items.select_related("product"):
        lead = item.product.lead_time_days if item.product and item.product.lead_time_days else min_lead_days()
        target_date = order.desired_date or timezone.localdate() + timedelta(days=lead)
        reference = f"order:{order.pk}:item:{item.pk}:task"
        if ProductionTask.objects.filter(reference=reference).exists():
            continue

        day = get_or_create_day(target_date)
        if day.remaining_capacity < 1:
            raise ValidationError(f"Capacidade esgotada para {target_date:%d/%m/%Y}.")

        slot = None
        candidates = list(
            ProductionSlot.objects.filter(day=day, is_active=True)
            .select_for_update()
            .order_by("time")
        )
        if candidates:
            for candidate in candidates:
                if candidate.remaining_capacity >= item.quantity:
                    slot = candidate
                    break
            if slot is None:
                raise ValidationError("Não há horário disponível para esta encomenda.")

        ProductionTask.objects.create(
            order=order,
            order_item=item,
            product=item.product,
            day=day,
            slot=slot,
            quantity=item.quantity,
            reference=reference,
            notes=item.custom_text or "",
        )
        created += 1

    # Garante que um dia existe mesmo para pedidos sem itens (rastreabilidade).
    get_or_create_day(base_date)
    return created


def available_slots(date) -> dict:
    """Capacidade disponível por dia/horário para a data informada."""
    day = ProductionDay.objects.filter(date=date).first()
    if not day:
        return {"date": date.isoformat(), "day_capacity": DEFAULT_CAPACITY,
                "remaining": DEFAULT_CAPACITY, "slots": []}

    slots = [
        {
            "id": slot.pk,
            "time": slot.time.strftime("%H:%M"),
            "capacity": slot.capacity,
            "remaining": slot.remaining_capacity,
        }
        for slot in ProductionSlot.objects.filter(day=day, is_active=True)
    ]
    return {
        "date": date.isoformat(),
        "day_capacity": day.capacity,
        "remaining": day.remaining_capacity,
        "blocked": day.is_blocked,
        "slots": slots,
    }
