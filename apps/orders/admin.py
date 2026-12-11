"""Administração inicial de pedidos (dashboard completo na Fase 5)."""

from django.contrib import admin

from apps.core.audit import AuditedAdmin

from .models import Coupon, Order, OrderItem, ShippingConfig


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("product_name", "options", "unit_price", "line_total", "quantity")
    can_delete = False


@admin.register(Order)
class OrderAdmin(AuditedAdmin):
    list_display = ("number", "customer_name", "status", "total", "payment_method", "created_at")
    list_filter = ("status", "payment_method", "delivery_mode")
    search_fields = ("number", "customer_name", "email", "phone")
    readonly_fields = ("number", "token", "created_at", "updated_at", "subtotal", "discount",
                       "delivery_fee", "total")
    inlines = [OrderItemInline]
    fieldsets = (
        (None, {"fields": ("number", "token", "status", "created_at", "updated_at")}),
        ("Cliente", {"fields": ("customer_name", "email", "phone")}),
        ("Entrega", {"fields": ("delivery_mode", "cep", "address", "complement", "city", "state",
                                "desired_date", "desired_time")}),
        ("Valores", {"fields": ("subtotal", "discount", "delivery_fee", "total", "coupon", "coupon_code")}),
        ("Observações", {"fields": ("payment_method", "notes", "lgpd_accepted", "deleted_at")}),
    )


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ("code", "type", "value", "used_count", "max_uses", "is_active")
    list_editable = ("is_active",)
    search_fields = ("code",)


@admin.register(ShippingConfig)
class ShippingConfigAdmin(admin.ModelAdmin):
    list_display = ("pickup_enabled", "delivery_enabled", "delivery_fee", "free_delivery_above")
