"""Registro no Django Admin das conversas do laboratório de IA."""

from django.contrib import admin

from .models import LabConversation, LabMessage, LabToolCall


class LabMessageInline(admin.TabularInline):
    model = LabMessage
    extra = 0
    readonly_fields = ("role", "content", "tool_name", "is_error", "created_at")


@admin.register(LabConversation)
class LabConversationAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "created_at", "updated_at")
    search_fields = ("title", "user__email")
    readonly_fields = ("token", "created_at", "updated_at")
    inlines = [LabMessageInline]


@admin.register(LabToolCall)
class LabToolCallAdmin(admin.ModelAdmin):
    list_display = ("created_at", "conversation", "tool", "error")
    list_filter = ("tool",)
    search_fields = ("conversation__title", "tool")
