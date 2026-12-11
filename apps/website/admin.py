"""Registro no Django Admin (uso técnico); operação diária acontece no painel."""

from django.contrib import admin

from .models import Differentiator, FaqItem, HomeContent, LegalPage, StoreProfile


@admin.register(HomeContent)
class HomeContentAdmin(admin.ModelAdmin):
    list_display = ("title", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("title", "headline")
    prepopulated_fields = {"slug": ("title",)}


@admin.register(Differentiator)
class DifferentiatorAdmin(admin.ModelAdmin):
    list_display = ("title", "icon", "position", "is_active")
    list_editable = ("position", "is_active")
    search_fields = ("title",)


@admin.register(StoreProfile)
class StoreProfileAdmin(admin.ModelAdmin):
    list_display = ("store_name", "is_active", "updated_at")


@admin.register(FaqItem)
class FaqItemAdmin(admin.ModelAdmin):
    list_display = ("question", "position", "is_active")
    list_editable = ("position", "is_active")
    search_fields = ("question",)


@admin.register(LegalPage)
class LegalPageAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "is_active", "updated_at")
    list_editable = ("is_active",)
    prepopulated_fields = {"slug": ("title",)}
