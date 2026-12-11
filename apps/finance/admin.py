"""Registro no Django Admin dos registros financeiros (exclusão lógica)."""

from django.contrib import admin

from apps.core.audit import AuditedAdmin

from .models import (
    AccountPayable,
    AccountReceivable,
    Expense,
    FinanceCategory,
    FinanceSettings,
    OtherIncome,
    RecurringExpense,
)


@admin.register(FinanceCategory)
class FinanceCategoryAdmin(AuditedAdmin):
    list_display = ("name", "type", "is_active")
    list_editable = ("is_active",)
    list_filter = ("type",)


@admin.register(Expense)
class ExpenseAdmin(AuditedAdmin):
    list_display = ("date", "description", "category", "amount", "is_paid")
    list_editable = ("is_paid",)
    list_filter = ("is_paid", "category")
    search_fields = ("description", "supplier", "reference")


@admin.register(OtherIncome)
class OtherIncomeAdmin(AuditedAdmin):
    list_display = ("date", "description", "amount", "is_received")
    list_editable = ("is_received",)
    search_fields = ("description", "reference")


@admin.register(AccountPayable)
class AccountPayableAdmin(AuditedAdmin):
    list_display = ("due_date", "description", "supplier", "amount", "status")
    list_editable = ("status",)
    list_filter = ("status",)


@admin.register(AccountReceivable)
class AccountReceivableAdmin(AuditedAdmin):
    list_display = ("due_date", "description", "customer_name", "amount", "status")
    list_editable = ("status",)
    list_filter = ("status",)


@admin.register(RecurringExpense)
class RecurringExpenseAdmin(AuditedAdmin):
    list_display = ("description", "amount", "frequency", "next_due_date", "is_active")
    list_editable = ("is_active",)


@admin.register(FinanceSettings)
class FinanceSettingsAdmin(admin.ModelAdmin):
    list_display = ("opening_balance", "opening_balance_date")
