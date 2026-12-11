"""Webhook oficial da WhatsApp Business Cloud API."""

import hashlib
import hmac
import json
import logging

from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from apps.customers.models import Customer

from . import client
from .agent import run_agent
from .models import Conversation, Message

logger = logging.getLogger(__name__)


def verify_signature(body: bytes, header: str) -> bool:
    secret = settings.WHATSAPP.get("APP_SECRET", "")
    if not secret or not header:
        return False
    if header.startswith("sha256="):
        expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, header.split("=", 1)[1].lower())
    if header.startswith("sha1="):
        expected = hmac.new(secret.encode(), body, hashlib.sha1).hexdigest()
        return hmac.compare_digest(expected, header.split("=", 1)[1].lower())
    return False


def process_message(payload: dict) -> None:
    message = payload.get("message") or {}
    value = payload.get("value") or {}
    wa_id = (message.get("id") or "").strip()
    phone = (message.get("from") or "").strip()
    if not phone or not wa_id:
        return
    if Message.objects.filter(message_id=wa_id).exists():
        return  # idempotência: Meta pode reenviar a mesma notificação
    if message.get("type") != "text":
        return

    text = (message.get("text") or {}).get("body", "")
    if not text:
        return

    contacts = value.get("contacts") or []
    contact_name = ""
    if contacts:
        contact_name = ((contacts[0].get("profile") or {}).get("name") or "")[:120]

    conversation, _ = Conversation.objects.get_or_create(phone=phone)
    if contact_name and not conversation.contact_name:
        conversation.contact_name = contact_name
    conversation.last_message_at = timezone.now()
    conversation.save(update_fields=["contact_name", "last_message_at", "updated_at"])

    if not conversation.customer:
        digits = "".join(ch for ch in phone if ch.isdigit())[-8:]
        match = None
        for candidate in Customer.objects.exclude(phone=""):
            if "".join(ch for ch in candidate.phone if ch.isdigit())[-8:] == digits:
                match = candidate
                break
        if match:
            conversation.customer = match
            conversation.save(update_fields=["customer", "updated_at"])

    Message.objects.create(
        conversation=conversation,
        direction=Message.DIRECTION_IN,
        sender="customer",
        body=text,
        message_id=wa_id,
        metadata={"timestamp": message.get("timestamp", "")},
    )

    client.mark_as_read(wa_id)
    run_agent(conversation, text)


@csrf_exempt
@require_http_methods(["GET", "POST"])
def webhook(request):
    if request.method == "GET":
        if (
            request.GET.get("hub.mode") == "subscribe"
            and request.GET.get("hub.verify_token")
            == settings.WHATSAPP.get("WEBHOOK_VERIFY_TOKEN", "")
            and settings.WHATSAPP.get("WEBHOOK_VERIFY_TOKEN")
        ):
            return HttpResponse(request.GET.get("hub.challenge", ""), content_type="text/plain")
        return HttpResponse("Forbidden", status=403)

    header = request.headers.get("X-Hub-Signature-256") or request.headers.get("X-Hub-Signature", "")
    if not verify_signature(request.body, header):
        return JsonResponse({"error": "invalid signature"}, status=401)

    try:
        data = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"error": "invalid payload"}, status=400)

    for entry in data.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value") or {}
            for message in value.get("messages") or []:
                try:
                    process_message({"message": message, "value": value})
                except Exception:  # nunca quebra o webhook por uma mensagem
                    logger.exception("Erro ao processar mensagem do WhatsApp")

    return JsonResponse({"status": "ok"})
