"""Registro no Django Admin de transações e eventos de webhook."""

from django.contrib import admin

from .models import PaymentTransaction, WebhookEvent


@admin.register(PaymentTransaction)
class PaymentTransactionAdmin(admin.ModelAdmin):
    list_display = ("created_at", "order", "payment_id", "payment_type", "status", "amount", "confirmed_at")
    list_filter = ("status", "payment_type", "provider")
    search_fields = ("payment_id", "order__number", "preference_id")
    readonly_fields = ("raw_payload", "created_at", "updated_at")


@admin.register(WebhookEvent)
class WebhookEventAdmin(admin.ModelAdmin):
    list_display = ("created_at", "event_id", "topic", "signature_valid", "status", "processed_at")
    list_filter = ("status", "signature_valid", "topic")
    search_fields = ("event_id", "error")
    readonly_fields = ("payload", "created_at", "updated_at")

    def has_add_permission(self, request):
        return False
