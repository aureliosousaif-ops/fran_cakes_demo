"""Máquina de estados única dos pedidos.

Todos os canais (painel, webhook, API, IA) devem usar `transition_order` para
garantir os mesmos efeitos de estoque, produção, financeiro, pontos, auditoria
e notificação.
"""

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Order

ALLOWED_TRANSITIONS = {
    Order.STATUS_RECEIVED: {
        Order.STATUS_AWAITING_PAYMENT,
        Order.STATUS_AWAITING_QUOTE,
        Order.STATUS_CONFIRMED,
        Order.STATUS_CANCELED,
    },
    Order.STATUS_AWAITING_PAYMENT: {Order.STATUS_CONFIRMED, Order.STATUS_CANCELED},
    Order.STATUS_AWAITING_QUOTE: {Order.STATUS_CONFIRMED, Order.STATUS_CANCELED},
    Order.STATUS_CONFIRMED: {
        Order.STATUS_IN_PRODUCTION, Order.STATUS_READY, Order.STATUS_CANCELED
    },
    Order.STATUS_IN_PRODUCTION: {Order.STATUS_READY, Order.STATUS_CANCELED},
    Order.STATUS_READY: {
        Order.STATUS_OUT_FOR_DELIVERY, Order.STATUS_COMPLETED, Order.STATUS_CANCELED
    },
    Order.STATUS_OUT_FOR_DELIVERY: {Order.STATUS_COMPLETED, Order.STATUS_CANCELED},
    Order.STATUS_COMPLETED: set(),
    Order.STATUS_CANCELED: set(),
}


def can_transition(current: str, new: str) -> bool:
    """Indica se a transição de status é permitida pela máquina de estados."""

    return new in ALLOWED_TRANSITIONS.get(current, set())


def _ensure_receivable(order):
    from apps.finance.models import AccountReceivable

    if AccountReceivable.objects.filter(order=order, status=AccountReceivable.STATUS_OPEN).exists():
        return
    AccountReceivable.objects.create(
        description=f"Pedido {order.number}",
        customer_name=order.customer_name,
        amount=order.total,
        due_date=order.desired_date or order.created_at.date(),
        status=AccountReceivable.STATUS_OPEN,
        order=order,
        notes="Recebível gerado automaticamente na confirmação do pedido.",
    )


@transaction.atomic
def transition_order(order: Order, new_status: str, *, user=None, note="", request=None) -> Order:
    """Aplica uma transição válida e todos os seus efeitos colaterais.

    Efeitos por destino: confirmação reserva estoque, cria tarefas e o
    recebível; produção consome as reservas; cancelamento estorna estoque e
    pontos. Tudo em uma transação e com ``select_for_update`` no pedido para
    que dois canais nunca apliquem o mesmo efeito duas vezes.
    """
    from apps.accounts.loyalty import award_points_for_order, revoke_points_for_order
    from apps.core.audit import log_action
    from apps.inventory.services import consume_order, release_order, reserve_order
    from apps.production.services import create_tasks_for_order

    from .notifications import send_status_notification

    order = Order.objects.select_for_update().get(pk=order.pk)
    old_status = order.status
    if not can_transition(old_status, new_status):
        raise ValidationError("Transição de status não permitida.")

    if new_status == Order.STATUS_CONFIRMED:
        reserve_order(order, user)
        create_tasks_for_order(order)
        _ensure_receivable(order)
    elif new_status == Order.STATUS_IN_PRODUCTION:
        consume_order(order, user)
    elif new_status == Order.STATUS_CANCELED:
        release_order(order, user)
        revoke_points_for_order(order)

    order.status = new_status
    order.save(update_fields=["status", "updated_at"])

    if new_status != Order.STATUS_CANCELED and old_status != Order.STATUS_CONFIRMED:
        award_points_for_order(order)

    log_action(
        request,
        "update",
        order,
        {"status": [old_status, new_status], "note": (note or "")[:500]},
    )
    send_status_notification(order, old_status, new_status)
    return order
