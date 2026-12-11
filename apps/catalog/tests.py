"""Testes do catálogo."""

from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.core.models import AppSetting
from apps.inventory.models import Ingredient, Recipe, RecipeIngredient

from .models import Category, PriceHistory, Product
from .pricing_suggestion import suggested_price


class CatalogTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(
            name="Categoria de teste", slug="categoria-de-teste"
        )
        self.product = Product.objects.create(
            name="Bolo de aniversário",
            slug="bolo-de-aniversario",
            category=self.category,
            price=Decimal("120.00"),
            is_available=True,
            is_featured=True,
            size_options="Pequeno\nMédio\nGrande",
        )

    def test_product_list_shows_available_products(self):
        response = self.client.get(reverse("catalog:product_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Bolo de aniversário")

    def test_unavailable_product_hidden_from_list(self):
        self.product.is_available = False
        self.product.save(update_fields=["is_available"])
        response = self.client.get(
            reverse("catalog:product_list"), {"disponibilidade": "available"}
        )
        self.assertNotContains(response, "Bolo de aniversário")

    def test_category_filter(self):
        response = self.client.get(
            reverse("catalog:product_list"), {"categoria": "categoria-de-teste"}
        )
        self.assertContains(response, "Categoria de teste")

    def test_search(self):
        response = self.client.get(reverse("catalog:product_list"), {"q": "aniversário"})
        self.assertContains(response, "Bolo de aniversário")

    def test_product_detail(self):
        response = self.client.get(self.product.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Prazo")

    def test_sizes_property(self):
        self.assertEqual(self.product.sizes, ["Pequeno", "Médio", "Grande"])


class PricingSuggestionTests(TestCase):
    def test_suggested_price_uses_cost_and_configured_margin(self):
        AppSetting.objects.create(key="pricing_margin_percent", value="50")
        product = Product.objects.create(
            name="Bolo custo", slug="bolo-custo", price=Decimal("80.00")
        )
        ingredient = Ingredient.objects.create(
            name="Ingrediente custo", slug="ingrediente-custo", unit_cost=Decimal("10.00")
        )
        recipe = Recipe.objects.create(product=product, yield_quantity=10)
        RecipeIngredient.objects.create(
            recipe=recipe, ingredient=ingredient, quantity=Decimal("10.000")
        )
        self.assertEqual(suggested_price(product), Decimal("15.00"))

        product.price = Decimal("90.00")
        product.save()
        history = PriceHistory.objects.get(product=product)
        self.assertEqual(history.old_price, Decimal("80.00"))
        self.assertEqual(history.new_price, Decimal("90.00"))
        self.assertEqual(history.cost, Decimal("10.00"))
        self.assertEqual(history.margin, Decimal("50"))


class CatalogApiTests(TestCase):
    def setUp(self):
        self.product = Product.objects.create(
            name="Bolo API", slug="bolo-api", price=Decimal("70.00"), is_available=True
        )

    def test_public_api_endpoints(self):
        for url in [
            "/api/v1/categorias/",
            "/api/v1/produtos/",
            "/api/v1/produtos/destaques/",
            f"/api/v1/produtos/{self.product.slug}/",
        ]:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)

    def test_api_search_and_ordering(self):
        response = self.client.get("/api/v1/produtos/?search=Bolo&ordering=price")
        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(len(response.json()["results"]), 1)

    def test_openapi_schema_and_docs(self):
        self.assertEqual(self.client.get("/api/v1/schema/").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/docs/").status_code, 200)
