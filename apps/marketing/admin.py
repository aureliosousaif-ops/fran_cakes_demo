"""Registro no Django Admin dos conteúdos de marketing."""

from django.contrib import admin

from .models import (
    Campaign,
    GalleryCategory,
    GalleryImage,
    InstagramPost,
    ProductReview,
    Testimonial,
)


@admin.register(GalleryCategory)
class GalleryCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "position", "is_active")
    list_editable = ("position", "is_active")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(GalleryImage)
class GalleryImageAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "position", "is_active")
    list_editable = ("position", "is_active")
    list_filter = ("category", "is_active")
    search_fields = ("title", "alt")


@admin.register(ProductReview)
class ProductReviewAdmin(admin.ModelAdmin):
    list_display = ("product", "customer", "rating", "is_approved", "is_verified_purchase", "created_at")
    list_editable = ("is_approved",)
    list_filter = ("is_approved", "is_verified_purchase", "rating")
    search_fields = ("product__name", "comment", "customer__email")


@admin.register(Testimonial)
class TestimonialAdmin(admin.ModelAdmin):
    list_display = ("name", "rating", "date", "is_demo", "is_active")
    list_editable = ("is_demo", "is_active")
    list_filter = ("is_demo", "is_active")


@admin.register(InstagramPost)
class InstagramPostAdmin(admin.ModelAdmin):
    list_display = ("__str__", "position", "is_active")
    list_editable = ("position", "is_active")


@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    list_display = ("name", "starts_at", "ends_at", "is_active")
    list_editable = ("is_active",)
    list_filter = ("is_active",)
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}
    filter_horizontal = ("products",)
