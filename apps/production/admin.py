"""Registro no Django Admin da agenda de produção."""

from django.contrib import admin

from apps.core.audit import AuditedAdmin

from .models import ProductionDay, ProductionSlot, ProductionTask


class ProductionSlotInline(admin.TabularInline):
    model = ProductionSlot
    extra = 1
    fields = ("time", "capacity", "is_active")


@admin.register(ProductionDay)
class ProductionDayAdmin(AuditedAdmin):
    list_display = ("date", "capacity", "scheduled_count", "remaining_capacity")
    inlines = [ProductionSlotInline]


@admin.register(ProductionTask)
class ProductionTaskAdmin(admin.ModelAdmin):
    list_display = ("day", "slot", "order", "product", "quantity", "status")
    list_editable = ("status",)
    list_filter = ("status", "day")
    search_fields = ("order__number", "product__name", "reference")
    readonly_fields = ("reference", "created_at", "updated_at")
