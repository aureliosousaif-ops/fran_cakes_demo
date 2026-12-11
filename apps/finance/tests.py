"""Testes do módulo financeiro."""

from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import RequestFactory, TestCase, override_settings
from django.utils import timezone

from apps.orders.models import Order

from .models import (
    AccountPayable,
    AccountReceivable,
    Expense,
    FinanceCategory,
    FinanceSettings,
    OtherIncome,
    RecurringExpense,
)
from .services import build_report, generate_recurring_expenses


class FinanceBase(TestCase):
    def setUp(self):
        self.today = date.today()
        self.expense_category = FinanceCategory.objects.create(
            name="Ingredientes teste", type=FinanceCategory.TYPE_EXPENSE
        )
        self.income_category = FinanceCategory.objects.create(
            name="Outras vendas teste", type=FinanceCategory.TYPE_INCOME
        )
        FinanceSettings.objects.create(opening_balance=Decimal("500.00"))

    def request(self, **params):
        return RequestFactory().get("/painel/financeiro/", params)


class FinanceServiceTests(FinanceBase):
    def test_report_uses_real_database_values(self):
        Order.objects.create(
            number="FM-FIN-1", customer_name="Ana", email="ana@example.com", phone="11999999999",
            status=Order.STATUS_CONFIRMED, total=Decimal("200.00"), subtotal=Decimal("200.00"),
            paid_at=None,
        )
        Order.objects.create(
            number="FM-FIN-2", customer_name="Bia", email="bia@example.com", phone="11999999998",
            status=Order.STATUS_COMPLETED, total=Decimal("300.00"), subtotal=Decimal("300.00"),
            paid_at=timezone.now(),  # Order.paid_at é DateTimeField; self.today é date.
        )
        OtherIncome.objects.create(
            description="Venda avulsa", amount=Decimal("50.00"), date=self.today,
            is_received=True, received_at=self.today,
        )
        Expense.objects.create(
            description="Compra de farinha", amount=Decimal("80.00"), date=self.today,
            category=self.expense_category, is_paid=True, paid_at=self.today,
        )
        AccountPayable.objects.create(description="Conta luz", amount=Decimal("100.00"),
                                      due_date=self.today)
        AccountReceivable.objects.create(description="Pedido aberto", amount=Decimal("70.00"),
                                         due_date=self.today)

        report = build_report(self.request(periodo="30"))
        self.assertEqual(report["gross_revenue"], Decimal("550.00"))
        self.assertEqual(report["received"], Decimal("350.00"))  # pedido 300 + entrada 50
        self.assertEqual(report["expenses"], Decimal("80.00"))
        self.assertEqual(report["payable_open"], Decimal("100.00"))
        self.assertEqual(report["receivable_open"], Decimal("70.00"))
        self.assertEqual(report["balance"], Decimal("770.00"))  # 500 + 300 + 50 - 80

    def test_cash_flow_excludes_unpaid_entries(self):
        Order.objects.create(
            number="FM-FIN-3", customer_name="Ana", email="ana@example.com", phone="11999999999",
            status=Order.STATUS_CONFIRMED, total=Decimal("100.00"), subtotal=Decimal("100.00"),
        )
        Expense.objects.create(description="Despesa não paga", amount=Decimal("40.00"),
                               date=self.today, is_paid=False)
        report = build_report(self.request(periodo="30"))
        self.assertEqual(report["received"], Decimal("0.00"))
        self.assertEqual(report["gross_revenue"], Decimal("100.00"))
        self.assertEqual(report["paid_expenses"], Decimal("0.00"))


class RecurringTests(FinanceBase):
    def test_generation_is_idempotent(self):
        RecurringExpense.objects.create(
            description="Aluguel", amount=Decimal("900.00"),
            next_due_date=self.today - timedelta(days=2),
            category=self.expense_category,
        )
        self.assertEqual(generate_recurring_expenses(), 1)
        self.assertEqual(generate_recurring_expenses(), 0)
        self.assertEqual(Expense.objects.count(), 1)
        expense = Expense.objects.get()
        self.assertFalse(expense.is_paid)
        self.assertEqual(expense.amount, Decimal("900.00"))


class FinanceApiTests(FinanceBase):
    def test_summary_requires_staff(self):
        self.assertIn(self.client.get("/api/v1/financeiro/resumo/").status_code, (401, 403))

    def test_summary_for_staff(self):
        from apps.core.models import User

        staff = User.objects.create_superuser(
            email="financeiro@example.com", password="senha-segura-123", name="Financeiro"
        )
        self.client.force_login(staff)
        response = self.client.get("/api/v1/financeiro/resumo/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("gross_revenue", response.json())


class RealizedProfitTests(TestCase):
    def test_realized_profit_uses_cash_data(self):
        from django.utils import timezone

        from apps.inventory.models import Ingredient, StockMovement
        from apps.payments.models import PaymentTransaction

        today = timezone.localdate()
        order = Order.objects.create(
            number="FM-LUCRO-1", customer_name="Ana", email="ana@example.com", phone="11999999999",
            status=Order.STATUS_CONFIRMED, total=Decimal("200.00"), subtotal=Decimal("200.00"),
            paid_at=timezone.now(),
        )
        PaymentTransaction.objects.create(
            order=order, payment_id="lucro-1", status=PaymentTransaction.STATUS_APPROVED,
            amount=Decimal("200.00"), confirmed_at=timezone.now(),
        )
        ingredient = Ingredient.objects.create(
            name="Ingrediente lucro", slug="ingrediente-lucro", quantity=Decimal("10.000")
        )
        StockMovement.objects.create(
            ingredient=ingredient, type=StockMovement.TYPE_CONSUMPTION,
            quantity=Decimal("2.000"), unit_cost=Decimal("30.00"), date=today,
        )
        Expense.objects.create(
            description="Energia", amount=Decimal("40.00"), date=today,
            is_paid=True, paid_at=today,
        )
        report = build_report(RequestFactory().get("/painel/financeiro/", {"periodo": "30"}))
        self.assertEqual(report["consumed_cost"], Decimal("60.00"))
        self.assertEqual(report["paid_expenses"], Decimal("40.00"))
        self.assertEqual(report["realized_profit"], Decimal("100.00"))


class RefundReconciliationTests(TestCase):
    @override_settings(MERCADOPAGO={
        "ACCESS_TOKEN": "fake", "PUBLIC_KEY": "fake", "WEBHOOK_SECRET": "fake",
        "INTEGRATION_ID": "",
    })
    def test_full_refund_does_not_double_count_realized_profit(self):
        from unittest.mock import patch

        from apps.payments.models import PaymentTransaction
        from apps.payments.services import refund_payment

        today = timezone.localdate()
        order = Order.objects.create(
            number="FM-REFUND-1", customer_name="Ana", email="ana@example.com", phone="11999999999",
            status=Order.STATUS_CONFIRMED, total=Decimal("600.00"), subtotal=Decimal("600.00"),
            paid_at=timezone.now(),
        )
        tx = PaymentTransaction.objects.create(
            order=order, payment_id="refund-1", status=PaymentTransaction.STATUS_APPROVED,
            amount=Decimal("600.00"), confirmed_at=timezone.now(),
        )
        request = RequestFactory().get("/painel/financeiro/", {"periodo": "30"})
        self.assertEqual(build_report(request)["received"], Decimal("600.00"))
        with patch("apps.payments.services._api", return_value={"id": 77}):
            refund_payment(tx)
        report = build_report(request)
        self.assertEqual(report["refunds"], Decimal("600.00"))
        self.assertEqual(report["received"], Decimal("0.00"))
        self.assertEqual(report["realized_profit"], Decimal("0.00"))


class FinanceModelTests(TestCase):
    def test_duplicate_category_is_rejected(self):
        FinanceCategory.objects.create(name="Energia", type=FinanceCategory.TYPE_EXPENSE)
        with self.assertRaises(Exception):
            FinanceCategory.objects.create(name="Energia", type=FinanceCategory.TYPE_EXPENSE)

    def test_singleton_settings(self):
        first = FinanceSettings.get_solo()
        first.opening_balance = Decimal("100.00")
        first.save()
        self.assertEqual(FinanceSettings.get_solo().pk, 1)
        self.assertEqual(FinanceSettings.objects.count(), 1)


class ReconciliationTests(FinanceBase):
    def test_received_uses_approved_payment_transaction(self):
        from datetime import datetime

        from django.utils import timezone

        from apps.payments.models import PaymentTransaction

        order = Order.objects.create(
            number="FM-REC-1", customer_name="Ana", email="ana@example.com", phone="11999999999",
            status=Order.STATUS_CONFIRMED, total=Decimal("300.00"), subtotal=Decimal("300.00"),
            paid_at=timezone.now(),
        )
        PaymentTransaction.objects.create(
            order=order,
            provider=PaymentTransaction.PROVIDER_MERCADOPAGO,
            payment_id="123456",
            status=PaymentTransaction.STATUS_APPROVED,
            amount=Decimal("250.00"),
            confirmed_at=timezone.now(),
        )
        report = build_report(self.request(periodo="30"))
        self.assertEqual(report["received"], Decimal("250.00"))
        self.assertEqual(report["reconciled_payments"], 1)

    def test_pending_payment_is_not_revenue(self):
        from apps.payments.models import PaymentTransaction

        order = Order.objects.create(
            number="FM-REC-2", customer_name="Bia", email="bia@example.com", phone="11988887777",
            status=Order.STATUS_AWAITING_PAYMENT, total=Decimal("300.00"), subtotal=Decimal("300.00"),
        )
        PaymentTransaction.objects.create(
            order=order,
            provider=PaymentTransaction.PROVIDER_MERCADOPAGO,
            payment_id="999",
            status=PaymentTransaction.STATUS_PENDING,
            amount=Decimal("300.00"),
        )
        report = build_report(self.request(periodo="30"))
        self.assertEqual(report["received"], Decimal("0.00"))
