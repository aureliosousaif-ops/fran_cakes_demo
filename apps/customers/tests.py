"""Testes do cadastro de clientes e do histórico de compras."""

from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.core.models import User
from apps.orders.models import Order

from .models import Customer


class CustomerModelTests(TestCase):
    def setUp(self):
        self.customer = Customer.objects.create(
            name="Ana Souza", email="ana@example.com", phone="11999999999"
        )

    def test_unique_email(self):
        from django.db import IntegrityError, transaction

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Customer.objects.create(name="Outra Ana", email="ana@example.com")

    def test_history_totals_ignore_canceled_orders(self):
        Order.objects.create(
            number="FM-CLI-1", customer=self.customer, customer_name=self.customer.name,
            email=self.customer.email, phone=self.customer.phone,
            status=Order.STATUS_COMPLETED, total=Decimal("100.00"), subtotal=Decimal("100.00"),
        )
        Order.objects.create(
            number="FM-CLI-2", customer=self.customer, customer_name=self.customer.name,
            email=self.customer.email, phone=self.customer.phone,
            status=Order.STATUS_CANCELED, total=Decimal("50.00"), subtotal=Decimal("50.00"),
        )
        self.assertEqual(self.customer.total_orders, 2)
        self.assertEqual(self.customer.total_spent, Decimal("100.00"))

    def test_empty_history(self):
        self.assertEqual(self.customer.total_orders, 0)
        self.assertEqual(self.customer.total_spent, 0)


class CustomerPanelAccessTests(TestCase):
    def test_customer_list_requires_staff(self):
        user = User.objects.create_user(
            email="visitante@example.com", password="senha-segura-123", name="Visitante"
        )
        self.client.force_login(user)
        response = self.client.get(reverse("admin_panel:customer_list"))
        self.assertEqual(response.status_code, 403)

    def test_superuser_can_list_customers(self):
        staff = User.objects.create_superuser(
            email="gestor@example.com", password="senha-segura-123", name="Gestor"
        )
        Customer.objects.create(name="Ana", email="ana@example.com")
        self.client.force_login(staff)
        response = self.client.get(reverse("admin_panel:customer_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ana@example.com")
