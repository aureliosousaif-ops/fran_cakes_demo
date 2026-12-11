"""Configuração do núcleo; conecta sinais de auditoria ao iniciar."""

from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"
    verbose_name = "Núcleo"

    def ready(self):
        from .audit import connect_signals

        connect_signals()
