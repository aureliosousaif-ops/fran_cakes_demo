"""Views de pagamento e webhook."""

import logging

import requests
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.orders.checkout import TOKEN_SESSION_KEY
from apps.orders.models import Order

from .services import (
    PaymentProviderNotConfigured,
    create_card_preference,
    create_pix_payment,
    is_configured,
    process_webhook,
    public_key,
)

logger = logging.getLogger(__name__)


def _accessible_order(request, token):
    tokens = request.session.get(TOKEN_SESSION_KEY, [])
    if str(token) not in tokens:
        return None
    return Order.objects.filter(token=token).first()


@require_POST
def payment_start(request, token, method):
    order = _accessible_order(request, token)
    if not order:
        messages.error(request, "Pedido não encontrado.")
        return redirect("website:home")

    if not is_configured():
        return render(request, "payments/start.html", {
            "order": order,
            "transaction": None,
            "configured": False,
            "method": method,
            "error": (
                "O pagamento online ainda não está ativo. Nenhum QR code ou cobrança foi gerado. "
                "A doceria entrará em contato para combinar o pagamento."
            ),
        })

    try:
        if method == "pix":
            transaction = create_pix_payment(order, request)
        elif method == "card":
            transaction = create_card_preference(order, request)
        else:
            messages.error(request, "Forma de pagamento inválida.")
            return redirect("orders:order_confirmation", token=token)
    except PaymentProviderNotConfigured:
        return render(request, "payments/start.html", {
            "order": order, "transaction": None, "configured": False,
            "method": method, "error": "Pagamento online indisponível no momento.",
        })
    except requests.RequestException as exc:
        logger.warning("Falha ao chamar o provedor de pagamento: %s", exc)
        return render(request, "payments/start.html", {
            "order": order, "transaction": None, "configured": True,
            "method": method,
            "error": "Não foi possível gerar o pagamento agora. Tente novamente em instantes.",
        })

    return render(request, "payments/start.html", {
        "order": order,
        "transaction": transaction,
        "configured": True,
        "method": method,
        "error": "",
        "public_key": public_key(),
    })


def payment_result(request, token):
    """Página de retorno: apenas lê o status gravado no banco. Nunca confirma pagamento."""
    order = _accessible_order(request, token)
    if not order:
        messages.error(request, "Pedido não encontrado.")
        return redirect("website:home")
    return render(request, "payments/result.html", {
        "order": order,
        "transaction": order.payment_transactions.order_by("-created_at").first(),
    })


@csrf_exempt
@require_POST
def webhook(request):
    """Webhook oficial do Mercado Pago (assinatura obrigatória)."""
    event, status_code = process_webhook(request, request.body)
    return JsonResponse(
        {
            "received": True,
            "event_id": event.event_id if event else None,
            "status": event.status if event else "invalid",
        },
        status=status_code,
    )
