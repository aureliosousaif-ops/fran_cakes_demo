"""Registro no Django Admin de conversas e configuração do agente."""

from django.contrib import admin

from .models import AgentConfig, Conversation, HandoffRecord, Message, ToolInvocation


@admin.register(AgentConfig)
class AgentConfigAdmin(admin.ModelAdmin):
    list_display = ("is_enabled", "ai_enabled", "working_hours_start", "working_hours_end")


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("__str__", "phone", "state", "assigned_to", "last_message_at", "order_count")
    list_filter = ("state",)
    search_fields = ("phone", "contact_name")


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("created_at", "conversation", "direction", "sender", "body")
    list_filter = ("direction", "sender")
    search_fields = ("body", "conversation__phone")


@admin.register(ToolInvocation)
class ToolInvocationAdmin(admin.ModelAdmin):
    list_display = ("created_at", "conversation", "tool", "error")
    list_filter = ("tool",)


@admin.register(HandoffRecord)
class HandoffRecordAdmin(admin.ModelAdmin):
    list_display = ("created_at", "conversation", "from_state", "to_state", "by_user")
    list_filter = ("to_state",)
