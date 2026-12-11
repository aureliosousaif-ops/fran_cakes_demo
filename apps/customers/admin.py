"""Registro no Django Admin do cadastro de clientes."""

from django.contrib import admin

from apps.core.audit import AuditedAdmin

from .models import Customer


@admin.register(Customer)
class CustomerAdmin(AuditedAdmin):
    list_display = ("name", "email", "phone", "total_orders", "created_at")
    search_fields = ("name", "email", "phone")
