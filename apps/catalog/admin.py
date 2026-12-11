"""Registro no Django Admin do catálogo; auditoria nas alterações."""

from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from apps.core.audit import AuditedAdmin

from .models import Category, OptionGroup, OptionValue, PriceHistory, Product, ProductImage


class OptionValueInline(admin.TabularInline):
    model = OptionValue
    extra = 1
    fields = ("name", "price_delta", "is_available", "position")


@admin.register(PriceHistory)
class PriceHistoryAdmin(admin.ModelAdmin):
    list_display = ("created_at", "product", "old_price", "new_price", "cost", "margin")
    search_fields = ("product__name",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(OptionGroup)
class OptionGroupAdmin(admin.ModelAdmin):
    list_display = ("name", "is_required", "allows_multiple", "position")
    list_editable = ("is_required", "allows_multiple", "position")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [OptionValueInline]


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1
    fields = ("image", "alt", "position")


@admin.register(Category)
class CategoryAdmin(AuditedAdmin):
    list_display = ("name", "is_active", "show_in_home", "position")
    list_editable = ("is_active", "show_in_home", "position")
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ("name",)


@admin.register(Product)
class ProductAdmin(AuditedAdmin):
    list_display = ("name", "category", "price", "is_available", "is_featured")
    list_editable = ("is_available", "is_featured", "price")
    list_filter = ("category", "is_available", "is_featured")
    search_fields = ("name", "slug", "short_description")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [ProductImageInline]
    fieldsets = (
        (None, {"fields": ("name", "slug", "category", "option_groups", "short_description", "description")}),
        (_("Comercial"), {"fields": ("price", "size_options", "lead_time_days", "is_available", "is_featured")}),
        (_("Mídia e informações"), {"fields": ("image", "ingredients_info")}),
    )
