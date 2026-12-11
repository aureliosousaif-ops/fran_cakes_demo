"""Endpoints públicos de catálogo."""

from django.db.models import Q
from rest_framework import generics
from rest_framework.permissions import AllowAny

from .models import Category, Product
from .serializers import CategorySerializer, ProductDetailSerializer, ProductListSerializer


class CategoryListView(generics.ListAPIView):
    serializer_class = CategorySerializer
    permission_classes = [AllowAny]
    queryset = Category.objects.filter(is_active=True)


class ProductListView(generics.ListAPIView):
    serializer_class = ProductListSerializer
    permission_classes = [AllowAny]
    filterset_fields = ["is_available", "is_featured", "category__slug"]
    search_fields = ["name", "short_description"]
    ordering_fields = ["price", "name", "created_at"]
    ordering = ["name"]

    def get_queryset(self):
        return Product.objects.select_related("category").all()

    def filter_queryset(self, queryset):
        queryset = super().filter_queryset(queryset)
        query = self.request.query_params.get("q")
        if query:
            queryset = queryset.filter(
                Q(name__icontains=query) | Q(short_description__icontains=query)
            )
        return queryset


class FeaturedProductListView(ProductListView):
    def get_queryset(self):
        return Product.objects.filter(is_featured=True, is_available=True).select_related("category")


class ProductDetailView(generics.RetrieveAPIView):
    serializer_class = ProductDetailSerializer
    permission_classes = [AllowAny]
    lookup_field = "slug"
    queryset = Product.objects.prefetch_related(
        "images", "option_groups__values"
    ).all()
