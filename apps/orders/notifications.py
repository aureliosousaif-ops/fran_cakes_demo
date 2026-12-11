"""E-mails transacionais de pedidos (nunca simulam confirmação de pagamento)."""

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string


def _send(subject, template, context, recipient):
    if not recipient:
        return False
    try:
        body = render_to_string(template, context)
        send_mail(
            subject,
            body,
            settings.DEFAULT_FROM_EMAIL,
            [recipient],
            fail_silently=True,
        )
        return True
    except Exception:
        # E-mail nunca pode impedir a criação do pedido.
        return False


def send_order_confirmation(order) -> bool:
    return _send(
        f"Pedido {order.number} recebido — {settings.BRAND['name']}",
        "email/order_confirmation.txt",
        {"order": order, "brand": settings.BRAND},
        order.email,
    )


def send_payment_confirmation(order) -> bool:
    return _send(
        f"Pagamento confirmado — Pedido {order.number}",
        "email/payment_confirmation.txt",
        {"order": order, "brand": settings.BRAND},
        order.email,
    )


def send_status_notification(order, old_status: str, new_status: str) -> bool:
    """Avisa o cliente sobre mudanças relevantes de status do pedido."""
    return _send(
        f"Pedido {order.number}: {order.get_status_display()}",
        "email/order_status.txt",
        {
            "order": order,
            "brand": settings.BRAND,
            "old_status": old_status,
            "new_status": new_status,
        },
        order.email,
    )
