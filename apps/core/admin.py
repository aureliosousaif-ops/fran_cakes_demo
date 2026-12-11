"""Administração do núcleo e dos logs de auditoria."""

from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import UserCreationForm
from django.utils.translation import gettext_lazy as _

from .audit import AuditedAdmin
from .hierarchy import ROLE_DEVELOPER
from .models import AppSetting, AuditLog, User


class RoleConsistencyMixin:
    """Impede que o Django Admin crie superusuário abaixo de DESENVOLVEDOR."""

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("is_superuser"):
            cleaned["role"] = ROLE_DEVELOPER
        elif cleaned.get("role") == ROLE_DEVELOPER:
            cleaned["is_superuser"] = True
            cleaned["is_staff"] = True
        return cleaned


class UserAdminForm(RoleConsistencyMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = "__all__"


class UserAdminCreationForm(RoleConsistencyMixin, UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("email",)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    model = User
    form = UserAdminForm
    add_form = UserAdminCreationForm
    ordering = ("-date_joined",)
    list_display = ("email", "name", "phone", "is_staff", "is_active", "date_joined")
    list_filter = ("is_staff", "is_superuser", "is_active")
    search_fields = ("email", "name", "phone")
    readonly_fields = ("date_joined", "last_login")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (_("Dados pessoais"), {"fields": ("name", "phone")}),
        (_("Permissões"), {"fields": ("is_active", "role", "is_staff", "is_superuser", "groups", "user_permissions")}),
        (_("Datas"), {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "name", "phone", "password1", "password2", "role", "is_staff", "is_superuser"),
            },
        ),
    )


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "user", "action", "model_label", "object_repr")
    list_filter = ("action", "created_at")
    search_fields = ("object_repr", "user__email", "ip_address")
    readonly_fields = ("created_at", "user", "action", "model_label", "object_id",
                       "object_repr", "changes", "ip_address", "user_agent")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AppSetting)
class AppSettingAdmin(admin.ModelAdmin):
    list_display = ("key", "is_active", "updated_at")
    list_editable = ("is_active",)
    search_fields = ("key", "description")
