"""Testes de estoque, receitas e idempotência."""

from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.catalog.models import Product
from apps.orders.models import Order, OrderItem

from .models import (
    Ingredient,
    Recipe,
    RecipeIngredient,
    StockMovement,
    StockReservation,
)
from .services import (
    adjust_stock,
    consume_order,
    order_production_cost,
    release_order,
    reserve_order,
    stock_shortages_for_product,
)


class StockBase(TestCase):
    def setUp(self):
        self.ingredient = Ingredient.objects.create(
            name="Farinha de trigo", slug="farinha-teste",
            quantity=Decimal("1000.000"), min_quantity=Decimal("200.000"),
            unit_cost=Decimal("4.00"), unit=Ingredient.UNIT_G,
        )
        self.product = Product.objects.create(
            name="Bolo teste estoque", slug="bolo-teste-estoque", price=Decimal("80.00")
        )
        self.recipe = Recipe.objects.create(product=self.product, yield_quantity=2)
        RecipeIngredient.objects.create(
            recipe=self.recipe, ingredient=self.ingredient, quantity=Decimal("200.000")
        )
        self.order = Order.objects.create(
            number="FM-ESTOQUE-1", customer_name="Ana", email="ana@example.com",
            phone="11999999999", total=Decimal("160.00"), subtotal=Decimal("160.00"),
        )
        self.item = OrderItem.objects.create(
            order=self.order, product=self.product, product_name=self.product.name,
            quantity=2, unit_price=Decimal("80.00"), line_total=Decimal("160.00"),
        )


class StockIntegrityTests(StockBase):
    def test_database_rejects_negative_quantity(self):
        from django.db import IntegrityError, transaction

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Ingredient.objects.create(
                    name="Ingrediente negativo", slug="ingrediente-negativo", quantity=Decimal("-1")
                )

    def test_stock_shortages_for_product(self):
        shortages = stock_shortages_for_product(self.product, 20)
        self.assertEqual(len(shortages), 1)
        self.assertIn("Farinha de trigo", shortages[0])

    def test_adjust_stock_records_date_and_cost(self):
        from datetime import date

        movement = adjust_stock(
            self.ingredient.pk, Decimal("5"), StockMovement.TYPE_IN,
            unit_cost=Decimal("7.50"), movement_date=date(2026, 1, 15),
            reason="Compra teste",
        )
        self.assertEqual(movement.date, date(2026, 1, 15))
        self.assertEqual(movement.unit_cost, Decimal("7.50"))
        self.ingredient.refresh_from_db()
        self.assertEqual(self.ingredient.unit_cost, Decimal("7.50"))


class IngredientTests(StockBase):
    def test_available_quantity_and_low_stock(self):
        self.assertEqual(self.ingredient.available_quantity, Decimal("1000.000"))
        self.assertFalse(self.ingredient.is_low_stock)
        self.ingredient.quantity = Decimal("180.000")
        self.ingredient.save(update_fields=["quantity"])
        self.assertTrue(self.ingredient.is_low_stock)

    def test_recipe_cost(self):
        self.assertEqual(self.recipe.total_cost, Decimal("800.00"))
        self.assertEqual(self.recipe.cost_per_unit, Decimal("400.00"))
        self.assertEqual(order_production_cost(self.order), Decimal("800.00"))


class MovementTests(StockBase):
    def test_in_and_out(self):
        adjust_stock(self.ingredient.pk, Decimal("100"), StockMovement.TYPE_IN, reference="in-1")
        self.ingredient.refresh_from_db()
        self.assertEqual(self.ingredient.quantity, Decimal("1100.000"))

        adjust_stock(self.ingredient.pk, Decimal("-50"), StockMovement.TYPE_OUT, reference="out-1")
        self.ingredient.refresh_from_db()
        self.assertEqual(self.ingredient.quantity, Decimal("1050.000"))

    def test_reference_is_idempotent(self):
        for _ in range(3):
            adjust_stock(self.ingredient.pk, Decimal("10"), StockMovement.TYPE_IN, reference="mesma-ref")
        self.ingredient.refresh_from_db()
        self.assertEqual(self.ingredient.quantity, Decimal("1010.000"))
        self.assertEqual(StockMovement.objects.filter(reference="mesma-ref").count(), 1)

    def test_negative_stock_is_rejected(self):
        with self.assertRaises(ValidationError):
            adjust_stock(self.ingredient.pk, Decimal("-2000"), StockMovement.TYPE_OUT, reference="erro")


class ReservationTests(StockBase):
    def test_reserve_is_idempotent(self):
        first = reserve_order(self.order)
        second = reserve_order(self.order)
        self.assertEqual(first, 1)
        self.assertEqual(second, 0)
        self.assertEqual(StockReservation.objects.filter(order=self.order).count(), 1)
        self.ingredient.refresh_from_db()
        self.assertEqual(self.ingredient.quantity, Decimal("1000.000"))
        self.assertEqual(self.ingredient.reserved_quantity, Decimal("200.000"))
        self.assertEqual(self.ingredient.available_quantity, Decimal("800.000"))

    def test_consume_deducts_once(self):
        reserve_order(self.order)
        self.assertEqual(consume_order(self.order), 1)
        self.assertEqual(consume_order(self.order), 0)
        self.ingredient.refresh_from_db()
        self.assertEqual(self.ingredient.quantity, Decimal("800.000"))
        self.assertEqual(self.ingredient.reserved_quantity, Decimal("0.000"))

    def test_release_restores_reserved(self):
        reserve_order(self.order)
        release_order(self.order)
        self.ingredient.refresh_from_db()
        self.assertEqual(self.ingredient.quantity, Decimal("1000.000"))
        self.assertEqual(self.ingredient.reserved_quantity, Decimal("0.000"))
        self.assertEqual(
            StockReservation.objects.get().state, StockReservation.STATE_RELEASED
        )

    def test_reverse_consumption(self):
        reserve_order(self.order)
        consume_order(self.order)
        release_order(self.order)
        self.ingredient.refresh_from_db()
        self.assertEqual(self.ingredient.quantity, Decimal("1000.000"))
        self.assertEqual(
            StockReservation.objects.get().state, StockReservation.STATE_REVERSED
        )

    def test_insufficient_stock_blocks_reservation(self):
        self.ingredient.quantity = Decimal("100.000")
        self.ingredient.save(update_fields=["quantity"])
        with self.assertRaises(ValidationError):
            reserve_order(self.order)


class RecipeCostTests(TestCase):
    def test_total_cost_includes_labor_and_packaging(self):
        product = Product.objects.create(name='Bolo custo', slug='bolo-custo', price=Decimal('100.00'))
        ingredient = Ingredient.objects.create(
            name='Farinha', slug='farinha-custo', unit='kg', quantity=Decimal('10.000'),
            unit_cost=Decimal('4.00')
        )
        recipe = Recipe.objects.create(
            product=product, yield_quantity=10, labor_cost=Decimal('15.00'),
            packaging_cost=Decimal('5.00')
        )
        RecipeIngredient.objects.create(recipe=recipe, ingredient=ingredient, quantity=Decimal('1.000'))
        self.assertEqual(recipe.total_cost, Decimal('24.00'))
        self.assertEqual(recipe.cost_per_unit, Decimal('2.40'))
