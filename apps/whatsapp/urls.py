"""Rotas do webhook do WhatsApp (verificação por assinatura)."""

from django.urls import path

from .webhook import webhook

app_name = "whatsapp"

urlpatterns = [
    path("webhooks/whatsapp/", webhook, name="webhook"),
]
