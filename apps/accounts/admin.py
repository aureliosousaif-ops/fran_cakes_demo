"""Registro no Django Admin dos modelos da área do cliente."""

from django.contrib import admin

from .models import Address, Consent, Favorite, LoyaltyAccount, LoyaltyTransaction


@admin.register(Address)
class AddressAdmin(admin.ModelAdmin):
    list_display = ("label", "user", "city", "state", "is_default")
    list_filter = ("is_default", "state")
    search_fields = ("recipient", "user__email")


@admin.register(Favorite)
class FavoriteAdmin(admin.ModelAdmin):
    list_display = ("user", "product")
    search_fields = ("user__email", "product__name")


@admin.register(LoyaltyAccount)
class LoyaltyAccountAdmin(admin.ModelAdmin):
    list_display = ("user", "points", "lifetime_points")
    search_fields = ("user__email",)


@admin.register(LoyaltyTransaction)
class LoyaltyTransactionAdmin(admin.ModelAdmin):
    list_display = ("account", "points", "reason", "created_at")


@admin.register(Consent)
class ConsentAdmin(admin.ModelAdmin):
    list_display = ("user", "kind", "accepted", "accepted_at")
    list_filter = ("kind", "accepted")
    search_fields = ("user__email",)
