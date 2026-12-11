"""Configuração do aplicativo do laboratório de IA."""

import logging

from django.apps import AppConfig


class AiLabConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.ai_lab"
    verbose_name = "Laboratório do Agente IA"

    def ready(self):
        # Evita que o SDK do Groq polua os logs com detalhes de requisição.
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("groq").setLevel(logging.WARNING)
