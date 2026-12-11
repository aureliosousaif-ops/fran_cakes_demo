"""Conversas, mensagens e configuração do agente de WhatsApp."""

from django.db import models
from django.db.models import F
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel


class AgentConfig(models.Model):
    """Configuração única do agente. Nenhuma instrução é inventada automaticamente."""

    is_enabled = models.BooleanField(_("agente ativo"), default=False)
    ai_enabled = models.BooleanField(_("usar modelo de linguagem"), default=False)
    persona_instructions = models.TextField(
        _("instruções de personalidade"),
        default=(
            "Você é a atendente virtual da Fran Menezes Doceria. "
            "Seja simpática, educada e acolhedora. Use emojis com moderação. "
            "Nunca invente produtos, preços, ingredientes, estoque, prazos ou pedidos. "
            "Use apenas as ferramentas disponíveis para consultar dados reais."
        ),
    )
    greeting = models.TextField(
        _("saudação"),
        default="Olá! Seja bem-vinda à Fran Menezes Doceria 🌸 Como posso ajudar?",
    )
    away_message = models.TextField(
        _("mensagem fora do horário"),
        default=(
            "Olá! Estamos fora do horário de atendimento. "
            "Deixe sua mensagem que responderemos em breve 🌷"
        ),
    )
    fallback_message = models.TextField(
        _("mensagem de fallback"),
        default=(
            "Desculpe, não consegui entender ou consultar isso agora. "
            "Vou encaminhar você para uma atendente humana."
        ),
    )
    working_hours_start = models.TimeField(_("início do atendimento"), default="09:00:00")
    working_hours_end = models.TimeField(_("fim do atendimento"), default="18:00:00")
    working_days = models.JSONField(
        _("dias de atendimento"),
        default=list,
        help_text=_("Lista de inteiros: 0=segunda ... 6=domingo. Vazia = todos os dias."),
    )
    handoff_note = models.TextField(_("nota de transferência"), blank=True)
    closed_dates = models.JSONField(
        _("datas sem atendimento"),
        default=list,
        blank=True,
        help_text=_("Lista de datas AAAA-MM-DD em que o agente não responde."),
    )

    class Meta:
        verbose_name = _("configuração do agente")
        verbose_name_plural = _("configuração do agente")

    def __str__(self) -> str:
        return "Configuração do agente de WhatsApp"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def is_working_now(self, now=None) -> bool:
        now = now or timezone.localtime()
        if self.working_days and now.weekday() not in self.working_days:
            return False
        if now.date().isoformat() in [str(d) for d in (self.closed_dates or [])]:
            return False
        return self.working_hours_start <= now.time() <= self.working_hours_end


class Conversation(TimeStampedModel):
    STATE_BOT = "bot"
    STATE_HUMAN = "human"
    STATE_PAUSED = "paused"
    STATE_CLOSED = "closed"

    STATE_CHOICES = [
        (STATE_BOT, _("Agente automático")),
        (STATE_HUMAN, _("Atendimento humano")),
        (STATE_PAUSED, _("Pausado")),
        (STATE_CLOSED, _("Encerrado")),
    ]

    phone = models.CharField(_("telefone"), max_length=20, unique=True)
    contact_name = models.CharField(_("nome do contato"), max_length=120, blank=True)
    state = models.CharField(_("estado"), max_length=10, choices=STATE_CHOICES, default=STATE_BOT)
    assigned_to = models.ForeignKey(
        "core.User", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="whatsapp_conversations", verbose_name=_("atendente"),
    )
    customer = models.ForeignKey(
        "customers.Customer", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="whatsapp_conversations", verbose_name=_("cliente"),
    )
    last_message_at = models.DateTimeField(_("última mensagem"), blank=True, null=True)
    notes = models.TextField(_("observações"), blank=True)

    class Meta:
        verbose_name = _("conversa")
        verbose_name_plural = _("conversas")
        # PostgreSQL e SQLite discordam sobre NULL em DESC; forçar NULL por último.
        ordering = [F("last_message_at").desc(nulls_last=True), "-created_at"]

    def __str__(self) -> str:
        return self.contact_name or self.phone

    @property
    def order_count(self) -> int:
        return self.orders.count()


class Message(TimeStampedModel):
    DIRECTION_IN = "in"
    DIRECTION_OUT = "out"

    DIRECTION_CHOICES = [
        (DIRECTION_IN, _("Recebida")),
        (DIRECTION_OUT, _("Enviada")),
    ]

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE,
                                     related_name="messages", verbose_name=_("conversa"))
    direction = models.CharField(_("direção"), max_length=3, choices=DIRECTION_CHOICES)
    sender = models.CharField(_("remetente"), max_length=20, default="customer")
    body = models.TextField(_("mensagem"))
    message_id = models.CharField(_("id da mensagem"), max_length=120, blank=True, unique=True)
    metadata = models.JSONField(_("metadados"), default=dict, blank=True)

    class Meta:
        verbose_name = _("mensagem")
        verbose_name_plural = _("mensagens")
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.get_direction_display()}: {self.body[:40]}"


class ToolInvocation(TimeStampedModel):
    """Registro de toda ferramenta usada pelo agente (auditoria do "não inventar")."""

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE,
                                     related_name="tool_invocations", verbose_name=_("conversa"))
    tool = models.CharField(_("ferramenta"), max_length=60)
    arguments = models.JSONField(_("argumentos"), default=dict, blank=True)
    result = models.JSONField(_("resultado"), default=dict, blank=True)
    error = models.TextField(_("erro"), blank=True)

    class Meta:
        verbose_name = _("chamada de ferramenta")
        verbose_name_plural = _("chamadas de ferramentas")
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.tool} — {self.conversation_id}"


class HandoffRecord(TimeStampedModel):
    """Registro estruturado de transferência entre agente e atendente humano."""

    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="handoffs",
        verbose_name=_("conversa"),
    )
    from_state = models.CharField(_("estado anterior"), max_length=10)
    to_state = models.CharField(_("novo estado"), max_length=10)
    by_user = models.ForeignKey(
        "core.User", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="whatsapp_handoffs", verbose_name=_("transferido por"),
    )
    reason = models.TextField(_("motivo"), blank=True)

    class Meta:
        verbose_name = _("transferência de atendimento")
        verbose_name_plural = _("transferências de atendimento")
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.conversation_id}: {self.from_state} → {self.to_state}"
