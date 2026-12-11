"""Serializers da API de catálogo."""

from rest_framework import serializers

from .models import Category, OptionGroup, OptionValue, Product, ProductImage


def absolute_url(request, file_field) -> str:
    if not file_field:
        return ""
    url = file_field.url
    return request.build_absolute_uri(url) if request else url


class CategorySerializer(serializers.ModelSerializer):
    image = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = ["id", "name", "slug", "description", "image", "position"]

    def get_image(self, obj) -> str:
        return absolute_url(self.context.get("request"), obj.image)


class OptionValueSerializer(serializers.ModelSerializer):
    price_delta = serializers.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        model = OptionValue
        fields = ["id", "name", "price_delta", "is_available"]


class OptionGroupSerializer(serializers.ModelSerializer):
    values = OptionValueSerializer(many=True, read_only=True)

    class Meta:
        model = OptionGroup
        fields = ["id", "name", "slug", "help_text", "is_required", "allows_multiple", "values"]


class ProductImageSerializer(serializers.ModelSerializer):
    image = serializers.SerializerMethodField()

    class Meta:
        model = ProductImage
        fields = ["id", "image", "alt", "position"]

    def get_image(self, obj) -> str:
        return absolute_url(self.context.get("request"), obj.image)


class ProductListSerializer(serializers.ModelSerializer):
    image = serializers.SerializerMethodField()
    category = CategorySerializer(read_only=True)

    class Meta:
        model = Product
        fields = [
            "id", "name", "slug", "short_description", "price", "image", "category",
            "is_available", "is_featured", "lead_time_days",
        ]

    def get_image(self, obj) -> str:
        return absolute_url(self.context.get("request"), obj.image)


class ProductDetailSerializer(ProductListSerializer):
    description = serializers.CharField()
    ingredients_info = serializers.CharField()
    sizes = serializers.ListField(child=serializers.CharField(), read_only=True)
    option_groups = OptionGroupSerializer(many=True, read_only=True)
    images = ProductImageSerializer(many=True, read_only=True)

    class Meta(ProductListSerializer.Meta):
        fields = ProductListSerializer.Meta.fields + [
            "description", "ingredients_info", "sizes", "option_groups", "images",
        ]
