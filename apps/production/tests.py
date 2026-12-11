"""Testes da agenda de produção."""

from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.catalog.models import Product
from apps.orders.models import Order, OrderItem

from .models import ProductionDay, ProductionSlot, ProductionTask
from .services import available_slots, create_tasks_for_order, get_or_create_day


class ProductionTests(TestCase):
    def setUp(self):
        self.product = Product.objects.create(
            name="Bolo produção", slug="bolo-producao", price=Decimal("90.00"), lead_time_days=2
        )
        self.order = Order.objects.create(
            number="FM-PROD-1", customer_name="Ana", email="ana@example.com", phone="11999999999",
            total=Decimal("90.00"), subtotal=Decimal("90.00"),
            desired_date=date.today() + timedelta(days=3),
        )
        self.item = OrderItem.objects.create(
            order=self.order, product=self.product, product_name=self.product.name,
            quantity=1, unit_price=Decimal("90.00"), line_total=Decimal("90.00"),
        )

    def test_task_creation_is_idempotent(self):
        self.assertEqual(create_tasks_for_order(self.order), 1)
        self.assertEqual(create_tasks_for_order(self.order), 0)
        self.assertEqual(ProductionTask.objects.filter(order=self.order).count(), 1)

    def test_task_uses_desired_date(self):
        create_tasks_for_order(self.order)
        task = ProductionTask.objects.get(order=self.order)
        self.assertEqual(task.day.date, self.order.desired_date)

    def test_capacity_validation(self):
        day = get_or_create_day(self.order.desired_date)
        day.capacity = 0
        day.save(update_fields=["capacity"])
        with self.assertRaises(ValidationError):
            create_tasks_for_order(self.order)

    def test_available_slots(self):
        day = get_or_create_day(self.order.desired_date)
        ProductionSlot.objects.create(day=day, time="10:00", capacity=2)
        data = available_slots(self.order.desired_date)
        self.assertEqual(data["day_capacity"], day.capacity)
        self.assertEqual(len(data["slots"]), 1)
        self.assertEqual(data["slots"][0]["remaining"], 2)

    def test_slots_api(self):
        response = self.client.get("/api/v1/producao/slots/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("slots", response.json())


class CapacityAndSlotTests(TestCase):
    def setUp(self):
        self.product = Product.objects.create(
            name="Bolo capacidade", slug="bolo-capacidade", price=Decimal("90.00"), lead_time_days=2
        )
        self.target = date.today() + timedelta(days=4)
        self.order = Order.objects.create(
            number="FM-CAP-1", customer_name="Ana", email="ana@example.com", phone="11999999999",
            total=Decimal("90.00"), subtotal=Decimal("90.00"), desired_date=self.target,
        )
        self.item = OrderItem.objects.create(
            order=self.order, product=self.product, product_name=self.product.name,
            quantity=1, unit_price=Decimal("90.00"), line_total=Decimal("90.00"),
        )

    def test_minimum_lead_is_enforced(self):
        from django.core.exceptions import ValidationError

        from .services import validate_capacity_for_date

        with self.assertRaises(ValidationError):
            validate_capacity_for_date(date.today() + timedelta(days=1))
        validate_capacity_for_date(self.target)

    def test_blocked_date_is_rejected(self):
        from django.core.exceptions import ValidationError

        from .models import ProductionDay
        from .services import validate_capacity_for_date

        day = ProductionDay.objects.create(date=self.target, capacity=10, is_blocked=True)
        with self.assertRaises(ValidationError):
            validate_capacity_for_date(day.date)

    def test_slot_capacity_is_used_and_respected(self):
        from django.core.exceptions import ValidationError

        from .models import ProductionDay, ProductionSlot
        from .services import create_tasks_for_order

        day = ProductionDay.objects.create(date=self.target, capacity=10)
        slot = ProductionSlot.objects.create(day=day, time="10:00", capacity=1)
        create_tasks_for_order(self.order)
        task = ProductionTask.objects.get(order=self.order)
        self.assertEqual(task.slot_id, slot.pk)

        second = Order.objects.create(
            number="FM-CAP-2", customer_name="Bia", email="bia@example.com", phone="11988887777",
            total=Decimal("90.00"), subtotal=Decimal("90.00"), desired_date=self.target,
        )
        OrderItem.objects.create(
            order=second, product=self.product, product_name=self.product.name,
            quantity=1, unit_price=Decimal("90.00"), line_total=Decimal("90.00"),
        )
        with self.assertRaises(ValidationError):
            create_tasks_for_order(second)
