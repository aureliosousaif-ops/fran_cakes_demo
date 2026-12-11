"""Registro no Django Admin de estoque e fichas técnicas."""

from django.contrib import admin

from apps.core.audit import AuditedAdmin

from .models import Ingredient, Recipe, RecipeIngredient, StockMovement, StockReservation


class RecipeIngredientInline(admin.TabularInline):
    model = RecipeIngredient
    extra = 1
    fields = ("ingredient", "quantity", "notes")


@admin.register(Ingredient)
class IngredientAdmin(AuditedAdmin):
    list_display = ("name", "category", "unit", "quantity", "available_quantity", "min_quantity", "unit_cost")
    list_editable = ("min_quantity", "unit_cost")
    list_filter = ("category", "is_active")
    search_fields = ("name", "supplier")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Recipe)
class RecipeAdmin(AuditedAdmin):
    list_display = ("name", "product", "yield_quantity", "total_cost", "is_active")
    search_fields = ("name", "product__name")
    inlines = [RecipeIngredientInline]


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ("created_at", "ingredient", "type", "quantity", "balance_after", "reference")
    list_filter = ("type", "ingredient")
    search_fields = ("reference", "reason", "ingredient__name")
    readonly_fields = ("reference", "balance_after", "created_at", "updated_at")

    def has_add_permission(self, request):
        return False


@admin.register(StockReservation)
class StockReservationAdmin(admin.ModelAdmin):
    list_display = ("created_at", "order", "ingredient", "quantity", "state", "reference")
    list_filter = ("state",)
    search_fields = ("reference", "order__number", "ingredient__name")
    readonly_fields = ("reference", "created_at", "updated_at")
