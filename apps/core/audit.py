"""Auditoria de operações administrativas e autenticação (LGPD / segurança)."""

from django.conf import settings
from django.contrib import admin
from django.contrib.auth.signals import user_logged_in, user_logged_out

from .models import AuditLog


def client_ip(request) -> str:
    """IP confiável para auditoria.

    ``X-Forwarded-For`` só é aceito quando a requisição veio de um proxy
    listado em ``TRUSTED_PROXY_IPS``; caso contrário, um cliente poderia
    falsificar o IP registrado nos logs.
    """
    if not request:
        return ""
    remote = request.META.get("REMOTE_ADDR", "")
    trusted = getattr(settings, "TRUST_X_FORWARDED_FOR", False)
    proxies = getattr(settings, "TRUSTED_PROXY_IPS", []) or []
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if trusted and remote in proxies and forwarded:
        # O proxy pode acrescentar endereços à direita; o primeiro valor é
        # controlado pelo cliente e não pode ser confiável. Percorre da direita
        # para a esquerda e usa o primeiro IP que não é um proxy conhecido.
        for candidate in reversed([part.strip() for part in forwarded.split(",") if part.strip()]):
            if candidate not in proxies:
                return candidate[:45]
    return remote[:45]


def log_action(request, action: str, instance=None, changes: dict | None = None, **kwargs):
    """Grava um evento de auditoria. Nunca lança exceção para não quebrar a operação."""
    try:
        user = getattr(request, "user", None)
        AuditLog.objects.create(
            user=user if user and user.is_authenticated else None,
            action=action,
            model_label=instance._meta.label if instance is not None else "",
            object_id=str(instance.pk) if instance is not None and instance.pk else "",
            object_repr=str(instance)[:240] if instance is not None else "",
            changes=changes or {},
            ip_address=client_ip(request),
            user_agent=(request.META.get("HTTP_USER_AGENT", "")[:300] if request else ""),
            **kwargs,
        )
    except Exception:  # pragma: no cover - auditoria não pode impedir a ação
        pass


class AuditedAdmin(admin.ModelAdmin):
    """Mixin para admins que registram criação/edição/exclusão."""

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        log_action(
            request,
            AuditLog.ACTION_UPDATE if change else AuditLog.ACTION_CREATE,
            obj,
            {"fields": list(form.changed_data)} if form else {},
        )

    def delete_model(self, request, obj):
        log_action(request, AuditLog.ACTION_DELETE, obj)
        super().delete_model(request, obj)


def on_login(sender, request, user, **kwargs):
    """Registra autenticação bem-sucedida com IP e user-agent."""

    log_action(request, AuditLog.ACTION_LOGIN, user)


def on_logout(sender, request, user, **kwargs):
    """Registra encerramento de sessão."""

    log_action(request, AuditLog.ACTION_LOGOUT, user)


def connect_signals():
    """Conecta os sinais de login/logout uma única vez (``dispatch_uid``)."""

    user_logged_in.connect(on_login, dispatch_uid="fran_audit_login")
    user_logged_out.connect(on_logout, dispatch_uid="fran_audit_logout")
