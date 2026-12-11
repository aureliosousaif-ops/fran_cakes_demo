"""Cliente da WhatsApp Business Cloud API (envio de mensagens)."""

import logging

import requests
from django.conf import settings

logger = logging.getLogger(__name__)


class WhatsAppNotConfigured(Exception):
    pass


def is_configured() -> bool:
    wa = settings.WHATSAPP
    return bool(wa.get("ACCESS_TOKEN") and wa.get("PHONE_NUMBER_ID"))


def _endpoint() -> str:
    version = settings.WHATSAPP.get("API_VERSION", "v21.0")
    return (
        f"https://graph.facebook.com/{version}/"
        f"{settings.WHATSAPP['PHONE_NUMBER_ID']}/messages"
    )


def send_text(to: str, text: str) -> dict:
    if not is_configured():
        raise WhatsAppNotConfigured()
    response = requests.post(
        _endpoint(),
        headers={
            "Authorization": f"Bearer {settings.WHATSAPP['ACCESS_TOKEN']}",
            "Content-Type": "application/json",
        },
        json={
            "messaging_product": "whatsapp",
            "to": to,
            "type": "text",
            "text": {"body": text[:4000], "preview_url": False},
        },
        timeout=15,
    )
    response.raise_for_status()
    return response.json()


def mark_as_read(message_id: str) -> dict:
    if not is_configured() or not message_id:
        return {}
    try:
        response = requests.post(
            _endpoint(),
            headers={
                "Authorization": f"Bearer {settings.WHATSAPP['ACCESS_TOKEN']}",
                "Content-Type": "application/json",
            },
            json={
                "messaging_product": "whatsapp",
                "status": "read",
                "message_id": message_id,
            },
            timeout=10,
        )
        return response.json() if response.ok else {}
    except requests.RequestException:
        return {}
