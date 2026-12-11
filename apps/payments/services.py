"""Integração com Mercado Pago.

Nenhuma confirmação de pagamento é aceita pelo retorno do navegador: apenas um
webhook com assinatura válida, relido da API do provedor, altera o status do pedido.
"""

import hashlib
import hmac
import json
import logging
import uuid
from decimal import Decimal

import requests
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, OperationalError, transaction
from django.urls import reverse
from django.utils.dateparse import parse_datetime
from django.utils import timezone

from apps.accounts.loyalty import award_points_for_order
from apps.core.utils import money
from apps.core.audit import log_action
from apps.orders.notifications import send_payment_confirmation
from apps.orders.models import Order

from .models import PaymentTransaction, RefundRecord, WebhookEvent

logger = logging.getLogger(__name__)
API_BASE = "https://api.mercadopago.com"


class PaymentProviderNotConfigured(Exception):
    """Integração desativada por falta de credenciais."""


class RefundUncertainError(Exception):
    """A API não confirmou se o estorno ocorreu; exige conciliação manual."""


def is_configured() -> bool:
    return bool(settings.MERCADOPAGO.get("ACCESS_TOKEN"))


def public_key() -> str:
    return settings.MERCADOPAGO.get("PUBLIC_KEY", "")


def _api(method: str, path: str, payload: dict | None = None) -> dict:
    if not is_configured():
        raise PaymentProviderNotConfigured()
    response = requests.request(
        method,
        f"{API_BASE}{path}",
        headers={
            "Authorization": f"Bearer {settings.MERCADOPAGO['ACCESS_TOKEN']}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=20,
    )
    response.raise_for_status()
    return response.json()


def _map_status(status: str) -> str:
    mapping = {
        "pending": PaymentTransaction.STATUS_PENDING,
        "in_process": PaymentTransaction.STATUS_PENDING,
        "approved": PaymentTransaction.STATUS_APPROVED,
        "rejected": PaymentTransaction.STATUS_REJECTED,
        "cancelled": PaymentTransaction.STATUS_CANCELED,
        "canceled": PaymentTransaction.STATUS_CANCELED,
        "refunded": PaymentTransaction.STATUS_REFUNDED,
    }
    return mapping.get(status, PaymentTransaction.STATUS_PENDING)


def _notification_url(request) -> str:
    configured = settings.BRAND.get("site_url", "").strip().rstrip("/")
    path = reverse("payments:webhook")
    if configured:
        return f"{configured}{path}"
    return request.build_absolute_uri(path) if request else ""


@transaction.atomic
def create_pix_payment(order: Order, request=None) -> PaymentTransaction:
    """Cria (ou reaproveita) um pagamento PIX para o pedido."""
    if not is_configured():
        raise PaymentProviderNotConfigured()

    existing = PaymentTransaction.objects.filter(
        order=order, payment_type="pix", status=PaymentTransaction.STATUS_PENDING
    ).first()
    if existing and existing.pix_qr_code:
        return existing

    payload = {
        "transaction_amount": float(order.total),
        "description": f"Pedido {order.number} — {settings.BRAND['name']}",
        "payment_method_id": "pix",
        "payer": {"email": order.email, "first_name": order.customer_name[:60]},
        "external_reference": order.number,
        "notification_url": _notification_url(request),
    }
    data = _api("POST", "/v1/payments", payload)
    interaction = data.get("point_of_interaction", {}).get("transaction_data", {})
    expires_at = parse_datetime(data.get("date_of_expiration") or "") if data.get("date_of_expiration") else None

    transaction, _ = PaymentTransaction.objects.update_or_create(
        provider=PaymentTransaction.PROVIDER_MERCADOPAGO,
        payment_id=str(data.get("id", "")),
        defaults={
            "order": order,
            "payment_type": "pix",
            "status": _map_status(data.get("status", "pending")),
            "amount": order.total,
            "pix_qr_code": interaction.get("qr_code", ""),
            "pix_qr_code_base64": interaction.get("qr_code_base64", ""),
            "pix_expires_at": expires_at,
            "raw_payload": data,
            "notes": f"PIX gerado para {order.number}",
        },
    )
    return transaction


@transaction.atomic
def create_card_preference(order: Order, request=None) -> PaymentTransaction:
    """Cria uma preferência de pagamento com cartão."""
    if not is_configured():
        raise PaymentProviderNotConfigured()

    existing = PaymentTransaction.objects.filter(
        order=order, payment_type="card", status=PaymentTransaction.STATUS_PENDING
    ).first()
    if existing and existing.checkout_url:
        return existing

    notify = _notification_url(request)
    payload = {
        "items": [{
            "title": f"Pedido {order.number} — {settings.BRAND['name']}",
            "quantity": 1,
            "currency_id": "BRL",
            "unit_price": float(order.total),
        }],
        "external_reference": order.number,
        "payer": {"email": order.email},
        "notification_url": notify,
        "back_urls": {
            "success": request.build_absolute_uri(reverse("payments:result", args=[order.token]))
            if request else "",
            "pending": request.build_absolute_uri(reverse("payments:result", args=[order.token]))
            if request else "",
            "failure": request.build_absolute_uri(reverse("payments:result", args=[order.token]))
            if request else "",
        },
        "auto_return": "approved",
    }
    data = _api("POST", "/v1/preferences", payload)
    transaction, _ = PaymentTransaction.objects.update_or_create(
        provider=PaymentTransaction.PROVIDER_MERCADOPAGO,
        preference_id=data.get("id", ""),
        defaults={
            "order": order,
            "payment_type": "card",
            "status": PaymentTransaction.STATUS_PENDING,
            "amount": order.total,
            "checkout_url": data.get("init_point", ""),
            "raw_payload": data,
            "notes": f"Preferência de cartão para {order.number}",
        },
    )
    return transaction


def _is_uncertain_provider_error(exc: Exception) -> bool:
    """Timeout/5xx podem ter chegado ao provedor; 4xx e falha de conexão não."""
    if isinstance(exc, requests.Timeout):
        return True
    if isinstance(exc, requests.ConnectionError):
        return False
    if isinstance(exc, requests.HTTPError):
        response = getattr(exc, "response", None)
        return bool(response is not None and response.status_code >= 500)
    return False


def refund_payment(
    payment: PaymentTransaction, reason: str = "",
    amount=None, reference: str = "",
) -> PaymentTransaction:
    """Estorno idempotente entre processos.

    Fase 1 (transação curta): valida e reserva a operação com ``select_for_update``
    e um ``RefundRecord`` pendente, protegido por constraints únicas.
    Fase 2: chama o provedor FORA da transação (sem manter locks no banco).
    Fase 3 (transação curta): aplica os efeitos locais e conclui o registro.

    Duas requisições simultâneas — mesmo com referências distintas — não geram
    dois estornos: a constraint ``uniq_pending_refund_per_transaction`` faz o
    segundo chamador desistir antes da chamada à API.
    """
    if not is_configured():
        raise PaymentProviderNotConfigured()

    ref = reference or uuid.uuid4().hex

    # Fase 1 — reserva da operação
    with transaction.atomic():
        tx = PaymentTransaction.objects.select_for_update().get(pk=payment.pk)
        if tx.status == PaymentTransaction.STATUS_REFUNDED:
            return tx
        if RefundRecord.objects.filter(
            transaction=tx, status=RefundRecord.STATUS_UNCERTAIN
        ).exists():
            raise RefundUncertainError(
                "Existe estorno com resultado incerto para este pagamento. "
                "Concilie no painel do Mercado Pago antes de tentar novamente."
            )
        if RefundRecord.objects.filter(reference=ref).exists():
            return tx
        if tx.status != PaymentTransaction.STATUS_APPROVED or not tx.payment_id:
            raise ValueError("Somente pagamentos aprovados com ID do provedor podem ser estornados.")

        remaining = money(tx.amount - tx.refunded_amount)
        to_refund = money(amount) if amount is not None else remaining
        if to_refund <= 0 or to_refund > remaining:
            raise ValueError("Valor de estorno inválido para esta transação.")

        try:
            RefundRecord.objects.create(
                transaction=tx, reference=ref, amount=to_refund,
                status=RefundRecord.STATUS_PENDING,
            )
        except (IntegrityError, OperationalError) as exc:
            # Outro processo reservou este pagamento/referência primeiro.
            # No PostgreSQL é IntegrityError; no SQLite shared-cache é
            # OperationalError "table is locked". Qualquer outro erro é real.
            if isinstance(exc, OperationalError) and "locked" not in str(exc).lower():
                raise
            return tx
        payment_id = tx.payment_id

    # Fase 2 — chamada externa fora da transação
    try:
        data = _api(
            "POST", f"/v1/payments/{payment_id}/refunds", {"amount": float(to_refund)}
        )
    except Exception as exc:
        uncertain = _is_uncertain_provider_error(exc)
        RefundRecord.objects.filter(reference=ref).update(
            status=(
                RefundRecord.STATUS_UNCERTAIN if uncertain else RefundRecord.STATUS_FAILED
            )
        )
        logger.warning(
            "Estorno %s: %s (%s)", ref,
            "resultado incerto" if uncertain else "falha confirmada", type(exc).__name__,
        )
        if uncertain:
            raise RefundUncertainError(
                "O provedor não confirmou o resultado do estorno. NÃO repetir a "
                "operação antes de conciliar o painel do Mercado Pago e o RefundRecord."
            ) from exc
        raise

    provider_id = str(data.get("id") or "")

    # Fase 3 — efeitos locais, também protegidos por lock
    from apps.core.audit import log_action
    from apps.finance.models import AccountReceivable
    from apps.inventory.services import release_order

    with transaction.atomic():
        tx = PaymentTransaction.objects.select_for_update().get(pk=payment.pk)
        references = list(tx.refund_references or [])
        for value in (ref, provider_id):
            if value and value not in references:
                references.append(value)

        tx.refunded_amount = money(tx.refunded_amount + to_refund)
        fully_refunded = tx.refunded_amount >= money(tx.amount) - Decimal("0.01")
        if fully_refunded:
            tx.status = PaymentTransaction.STATUS_REFUNDED
        tx.notes = (
            (tx.notes + " | " if tx.notes else "")
            + f"Estorno de R$ {to_refund}. {reason}".strip()
        )
        tx.refund_references = references
        tx.raw_payload = data
        tx.save(update_fields=[
            "status", "notes", "refunded_amount", "refund_references",
            "raw_payload", "updated_at",
        ])

        order = tx.order
        if fully_refunded:
            release_order(order, None)
            order.paid_at = None
            order.save(update_fields=["paid_at", "updated_at"])
            AccountReceivable.objects.filter(
                order=order, status=AccountReceivable.STATUS_OPEN
            ).update(status=AccountReceivable.STATUS_CANCELED)
        else:
            AccountReceivable.objects.filter(
                order=order, status=AccountReceivable.STATUS_OPEN
            ).update(amount=money(order.total - tx.refunded_amount))

        RefundRecord.objects.filter(reference=ref).update(
            status=RefundRecord.STATUS_SUCCESS, provider_id=provider_id
        )
        log_action(None, "update", order, {
            "payment": "refunded" if fully_refunded else "partially_refunded",
            "amount": str(to_refund), "reason": reason[:200],
        })
    return PaymentTransaction.objects.get(pk=payment.pk)


def verify_signature(request, body: bytes) -> bool:
    """Valida ``x-signature`` do Mercado Pago com HMAC-SHA256.

    Aceita os formatos de manifest vigentes e o legado, para não rejeitar
    notificações de contas configuradas com versões diferentes do webhook.
    """
    secret = settings.MERCADOPAGO.get("WEBHOOK_SECRET", "")
    header = request.headers.get("X-Signature", "")
    if not secret or not header:
        return False

    parts = dict(
        part.split("=", 1) for part in header.split(",") if "=" in part
    )
    ts, received = parts.get("ts", "").strip(), parts.get("v1", "").strip()
    if not ts or not received:
        return False

    payload = {}
    try:
        payload = json.loads(body.decode("utf-8")) if body else {}
    except (ValueError, UnicodeDecodeError):
        pass

    data_id = request.GET.get("data.id") or (payload.get("data") or {}).get("id", "")
    request_id = request.headers.get("X-Request-Id", "")

    manifests = [
        f"id:{data_id};request-id:{request_id};ts:{ts};",
        f"id:{data_id};ts:{ts};",
        f"{data_id}:{ts}",
    ]
    for manifest in manifests:
        expected = hmac.new(secret.encode(), manifest.encode(), hashlib.sha256).hexdigest()
        if hmac.compare_digest(expected, received.lower()):
            return True
    return False


@transaction.atomic
def process_webhook(request, body: bytes):
    """Processa uma notificação. Retorna ``(event, http_status)``."""
    try:
        payload = json.loads(body.decode("utf-8")) if body else {}
    except (ValueError, UnicodeDecodeError):
        return None, 400

    # A autenticidade vem PRIMEIRO: notificação inválida nunca pode gravar evento
    # nem ocupar um event_id que uma notificação legítima usaria depois.
    if not verify_signature(request, body):
        logger.warning("Webhook Mercado Pago rejeitado: assinatura inválida")
        return None, 401

    topic = request.GET.get("topic") or payload.get("type", "")
    action = payload.get("action", "")
    data_id = request.GET.get("data.id") or (payload.get("data") or {}).get("id", "")
    # ID real da notificação do provedor, não uma chave derivada do payload.
    raw_event_id = request.GET.get("id") or payload.get("id")
    event_id = str(raw_event_id or f"{topic}:{data_id}:{action}" or "unknown")

    existing = WebhookEvent.objects.filter(event_id=event_id).first()
    if existing:
        return existing, 200  # idempotente

    event = WebhookEvent.objects.create(
        event_id=event_id,
        topic=topic,
        action=action,
        signature_valid=True,
        payload=payload,
        status=WebhookEvent.STATUS_RECEIVED,
    )


    if not is_configured() or not data_id:
        event.status = WebhookEvent.STATUS_IGNORED
        event.error = "Provedor não configurado ou id de pagamento ausente."
        event.save(update_fields=["status", "error", "updated_at"])
        return event, 200

    # Nunca confia somente no payload: relê o pagamento na API do provedor.
    try:
        payment = _api("GET", f"/v1/payments/{data_id}")
    except requests.RequestException as exc:
        logger.warning("Falha ao reler pagamento no webhook: %s", type(exc).__name__)
        event.status = WebhookEvent.STATUS_FAILED
        event.error = "Não foi possível consultar o provedor; a notificação será retriagada."
        event.save(update_fields=["status", "error", "updated_at"])
        return event, 502
    external_reference = str(payment.get("external_reference", ""))

    transaction = PaymentTransaction.objects.filter(
        provider=PaymentTransaction.PROVIDER_MERCADOPAGO,
        payment_id=str(data_id),
    ).first()

    if transaction is None:
        order = Order.objects.filter(number=external_reference).first()
        if not order:
            event.status = WebhookEvent.STATUS_IGNORED
            event.error = "Pedido não encontrado para a referência externa."
            event.save(update_fields=["status", "error", "updated_at"])
            return event, 200
        transaction = PaymentTransaction.objects.create(
            order=order, payment_id=str(data_id), amount=Decimal(str(payment.get("transaction_amount", 0))),
            raw_payload=payment, payment_type=payment.get("payment_method_id", ""),
        )

    if transaction.order.number != external_reference:
        event.status = WebhookEvent.STATUS_IGNORED
        event.error = "Referência externa não corresponde ao pedido da transação."
        event.save(update_fields=["status", "error", "updated_at"])
        return event, 200

    new_status = _map_status(payment.get("status", "pending"))
    if new_status == PaymentTransaction.STATUS_APPROVED:
        order = Order.objects.select_for_update().get(pk=transaction.order_id)
        if order.status != Order.STATUS_CANCELED and not transaction.is_confirmed:
            transaction.status = PaymentTransaction.STATUS_APPROVED
            transaction.confirmed_at = timezone.now()
            transaction.webhook_event_id = str(event_id)
            transaction.raw_payload = payment
            transaction.save(update_fields=[
                "status", "confirmed_at", "webhook_event_id", "raw_payload", "updated_at"
            ])
            from apps.orders.status_service import transition_order

            try:
                transition_order(
                    order, Order.STATUS_CONFIRMED,
                    note="Pagamento aprovado via webhook", request=request,
                )
            except ValidationError as exc:
                event.status = WebhookEvent.STATUS_FAILED
                event.error = "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
                event.save(update_fields=["status", "error", "updated_at"])
                return event, 200
            order.paid_at = timezone.now()
            order.save(update_fields=["paid_at", "updated_at"])
            send_payment_confirmation(order)
            event.status = WebhookEvent.STATUS_PROCESSED
        else:
            event.status = WebhookEvent.STATUS_IGNORED
            event.error = "Pedido cancelado ou pagamento já confirmado."
    else:
        transaction.status = new_status
        transaction.raw_payload = payment
        transaction.save(update_fields=["status", "raw_payload", "updated_at"])
        event.status = WebhookEvent.STATUS_PROCESSED

    event.processed_at = timezone.now()
    event.save(update_fields=["status", "error", "processed_at", "updated_at"])
    return event, 200
