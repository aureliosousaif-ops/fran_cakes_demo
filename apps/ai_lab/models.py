"""Conversas isoladas do Laboratório do Agente IA."""

import uuid

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel


class LabConversation(TimeStampedModel):
    """Conversa de teste pertencente a um único usuário do painel."""

    user = models.ForeignKey(
        "core.User", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="ai_lab_conversations", verbose_name=_("usuário"),
    )
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    title = models.CharField(_("título"), max_length=120, default="Nova conversa")
    # Dados do cliente ficam separados do histórico de mensagens.
    customer_data = models.JSONField(_("dados do cliente"), default=dict, blank=True)

    class Meta:
        verbose_name = _("conversa do laboratório")
        verbose_name_plural = _("conversas do laboratório")
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"{self.title} ({self.pk})"

    def save(self, *args, **kwargs):
        if self.pk and self.title == "Nova conversa" and self.messages.exists():
            first = self.messages.filter(role="user").order_by("created_at").first()
            if first:
                self.title = first.content[:80]
        super().save(*args, **kwargs)


class LabMessage(TimeStampedModel):
    ROLE_USER = "user"
    ROLE_ASSISTANT = "assistant"
    ROLE_TOOL = "tool"

    ROLE_CHOICES = [
        (ROLE_USER, _("Usuário")),
        (ROLE_ASSISTANT, _("Assistente")),
        (ROLE_TOOL, _("Ferramenta")),
    ]

    conversation = models.ForeignKey(
        LabConversation, on_delete=models.CASCADE, related_name="messages",
        verbose_name=_("conversa"),
    )
    role = models.CharField(_("função"), max_length=12, choices=ROLE_CHOICES)
    content = models.TextField(_("conteúdo"))
    tool_name = models.CharField(_("ferramenta"), max_length=60, blank=True)
    is_error = models.BooleanField(_("erro"), default=False)

    class Meta:
        verbose_name = _("mensagem do laboratório")
        verbose_name_plural = _("mensagens do laboratório")
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.get_role_display()}: {self.content[:50]}"


class LabToolCall(TimeStampedModel):
    """Auditoria das ferramentas controladas executadas pelo modelo."""

    conversation = models.ForeignKey(
        LabConversation, on_delete=models.CASCADE, related_name="tool_calls",
        verbose_name=_("conversa"),
    )
    tool = models.CharField(_("ferramenta"), max_length=60)
    arguments = models.JSONField(_("argumentos"), default=dict, blank=True)
    result = models.JSONField(_("resultado"), default=dict, blank=True)
    error = models.TextField(_("erro"), blank=True)

    class Meta:
        verbose_name = _("chamada de ferramenta do laboratório")
        verbose_name_plural = _("chamadas de ferramentas do laboratório")
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.tool} — {self.conversation_id}"
