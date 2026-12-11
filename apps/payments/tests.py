"""Testes de pagamento: nenhuma confirmação sem webhook validado."""

import hashlib
import hmac
import json
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.orders.checkout import TOKEN_SESSION_KEY
from apps.orders.models import Order

from .models import PaymentTransaction, WebhookEvent
from .services import PaymentProviderNotConfigured, create_pix_payment, is_configured

MERCADOPAGO = {
    "ACCESS_TOKEN": "TEST-ACCESS-TOKEN",
    "PUBLIC_KEY": "TEST-PUBLIC-KEY",
    "WEBHOOK_SECRET": "test-webhook-secret",
    "INTEGRATION_ID": "",
}


class PaymentBase(TestCase):
    def setUp(self):
        self.order = Order.objects.create(
            number="FM-PAGAMENTO-1", customer_name="Ana", email="ana@example.com",
            phone="11999999999", status=Order.STATUS_AWAITING_PAYMENT,
            total=Decimal("120.00"), subtotal=Decimal("120.00"),
        )
        session = self.client.session
        session[TOKEN_SESSION_KEY] = [str(self.order.token)]
        session.save()

    def signature(self, data_id, ts="1700000000", request_id=""):
        manifest = f"id:{data_id};request-id:{request_id};ts:{ts};"
        digest = hmac.new(
            MERCADOPAGO["WEBHOOK_SECRET"].encode(), manifest.encode(), hashlib.sha256
        ).hexdigest()
        return f"ts={ts},v1={digest}"

    def webhook(self, status="approved", reference=None, signature=None, event_id="evt-1"):
        body = json.dumps({
            "id": int(event_id.split("-")[1]) if event_id.split("-")[-1].isdigit() else 1,
            "type": "payment",
            "action": "payment.updated",
            "data": {"id": "123456"},
        }).encode()
        return self.client.post(
            reverse("payments:webhook"),
            data=body,
            content_type="application/json",
            HTTP_X_SIGNATURE=signature if signature is not None else self.signature("123456"),
            HTTP_X_REQUEST_ID="",
        )


class IntegrationDisabledTests(PaymentBase):
    def test_provider_is_not_configured_by_default(self):
        self.assertFalse(is_configured())
        with self.assertRaises(PaymentProviderNotConfigured):
            create_pix_payment(self.order)

    def test_payment_page_does_not_generate_fake_qr(self):
        response = self.client.post(
            reverse("payments:payment_start", args=[self.order.token, "pix"])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "não está ativo")
        self.assertFalse(PaymentTransaction.objects.exists())

    def test_result_page_never_confirms_order(self):
        response = self.client.get(reverse("payments:result", args=[self.order.token]))
        self.assertEqual(response.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.STATUS_AWAITING_PAYMENT)
        self.assertIsNone(self.order.paid_at)


@override_settings(MERCADOPAGO=MERCADOPAGO)
class WebhookTests(PaymentBase):
    def test_invalid_signature_is_rejected_without_poisoning_event_id(self):
        response = self.webhook(signature="ts=1,v1=invalido")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(WebhookEvent.objects.count(), 0)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.STATUS_AWAITING_PAYMENT)

    @patch("apps.payments.services._api")
    def test_legitimate_notification_after_invalid_one_is_processed(self, mock_api):
        mock_api.return_value = {
            "id": 123456, "status": "approved",
            "external_reference": self.order.number, "transaction_amount": 120.00,
        }
        self.assertEqual(self.webhook(signature="ts=1,v1=invalido").status_code, 401)
        response = self.webhook()
        self.assertEqual(response.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.STATUS_CONFIRMED)
        self.assertEqual(WebhookEvent.objects.count(), 1)

    @patch("apps.payments.services._api")
    def test_approved_payment_confirms_order(self, mock_api):
        mock_api.return_value = {
            "id": 123456,
            "status": "approved",
            "external_reference": self.order.number,
            "transaction_amount": 120.00,
            "payment_method_id": "pix",
        }
        response = self.webhook()
        self.assertEqual(response.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.STATUS_CONFIRMED)
        self.assertIsNotNone(self.order.paid_at)
        transaction = PaymentTransaction.objects.get(payment_id="123456")
        self.assertTrue(transaction.is_confirmed)
        self.assertEqual(WebhookEvent.objects.get().status, WebhookEvent.STATUS_PROCESSED)

    @patch("apps.payments.services._api")
    def test_duplicate_webhook_does_not_confirm_twice(self, mock_api):
        mock_api.return_value = {
            "id": 123456, "status": "approved",
            "external_reference": self.order.number, "transaction_amount": 120.00,
        }
        self.webhook(event_id="evt-1")
        self.webhook(event_id="evt-1")
        self.assertEqual(WebhookEvent.objects.count(), 1)
        self.assertEqual(PaymentTransaction.objects.count(), 1)
        self.assertEqual(mock_api.call_count, 1)
        self.assertEqual(self.order.items.count(), 0)  # sanity

    @patch("apps.payments.services._api")
    def test_pending_payment_does_not_confirm_order(self, mock_api):
        mock_api.return_value = {
            "id": 123456, "status": "pending",
            "external_reference": self.order.number, "transaction_amount": 120.00,
        }
        self.webhook(event_id="evt-2")
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.STATUS_AWAITING_PAYMENT)
        self.assertEqual(PaymentTransaction.objects.get().status, PaymentTransaction.STATUS_PENDING)

    @patch("apps.payments.services._api")
    def test_wrong_external_reference_is_ignored(self, mock_api):
        mock_api.return_value = {
            "id": 123456, "status": "approved",
            "external_reference": "OUTRO-PEDIDO", "transaction_amount": 120.00,
        }
        self.webhook(event_id="evt-3")
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.STATUS_AWAITING_PAYMENT)
        self.assertEqual(WebhookEvent.objects.get().status, WebhookEvent.STATUS_IGNORED)


@override_settings(MERCADOPAGO=MERCADOPAGO)
class WebhookStockTests(PaymentBase):
    def signature(self, data_id, ts="1700000000", request_id=""):
        manifest = f"id:{data_id};request-id:{request_id};ts:{ts};"
        digest = hmac.new(
            MERCADOPAGO["WEBHOOK_SECRET"].encode(), manifest.encode(), hashlib.sha256
        ).hexdigest()
        return f"ts={ts},v1={digest}"

    def webhook(self):
        body = json.dumps({
            "id": 1, "type": "payment", "action": "payment.updated",
            "data": {"id": "123456"},
        }).encode()
        return self.client.post(
            reverse("payments:webhook"),
            data=body,
            content_type="application/json",
            HTTP_X_SIGNATURE=self.signature("123456"),
            HTTP_X_REQUEST_ID="",
        )

    @patch("apps.payments.services._api")
    def test_approved_webhook_reserves_stock_and_creates_receivable(self, mock_api):
        from apps.catalog.models import Product
        from apps.finance.models import AccountReceivable
        from apps.inventory.models import Ingredient, Recipe, RecipeIngredient, StockReservation
        from apps.orders.models import OrderItem

        ingredient = Ingredient.objects.create(
            name="Ingrediente webhook", slug="ingrediente-webhook", quantity=Decimal("100.000")
        )
        product = Product.objects.create(
            name="Bolo webhook", slug="bolo-webhook", price=self.order.total, is_available=True
        )
        recipe = Recipe.objects.create(product=product, yield_quantity=1)
        RecipeIngredient.objects.create(
            recipe=recipe, ingredient=ingredient, quantity=Decimal("50.000")
        )
        OrderItem.objects.create(
            order=self.order, product=product, product_name=product.name,
            quantity=1, unit_price=self.order.total, line_total=self.order.total,
        )
        mock_api.return_value = {
            "id": 987, "status": "approved",
            "external_reference": self.order.number, "transaction_amount": float(self.order.total),
        }
        response = self.webhook()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(StockReservation.objects.filter(order=self.order).exists())
        self.assertTrue(AccountReceivable.objects.filter(order=self.order).exists())


class PixGenerationTests(PaymentBase):
    @override_settings(MERCADOPAGO=MERCADOPAGO)
    @patch("apps.payments.services._api")
    def test_pix_payment_is_created_and_reused(self, mock_api):
        mock_api.return_value = {
            "id": 777,
            "status": "pending",
            "point_of_interaction": {
                "transaction_data": {"qr_code": "000201PIX...", "qr_code_base64": "aGVsbG8="}
            },
        }
        first = create_pix_payment(self.order)
        second = create_pix_payment(self.order)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(PaymentTransaction.objects.count(), 1)
        self.assertEqual(mock_api.call_count, 1)
        self.assertEqual(first.pix_qr_code, "000201PIX...")


@override_settings(MERCADOPAGO=MERCADOPAGO)
class RefundAndExpiryTests(PaymentBase):
    def test_pix_expiry_is_stored_from_provider(self):
        response = {
            "id": 987654,
            "status": "pending",
            "date_of_expiration": "2026-12-01T12:00:00.000Z",
            "point_of_interaction": {
                "transaction_data": {"qr_code": "000201", "qr_code_base64": "YWJj"}
            },
        }
        with patch("apps.payments.services._api", return_value=response):
            transaction = create_pix_payment(self.order)
        self.assertIsNotNone(transaction.pix_expires_at)

    def test_refund_calls_provider_and_is_idempotent(self):
        from .services import refund_payment

        transaction = PaymentTransaction.objects.create(
            order=self.order,
            provider=PaymentTransaction.PROVIDER_MERCADOPAGO,
            payment_id="555",
            status=PaymentTransaction.STATUS_APPROVED,
            amount=Decimal("120.00"),
        )
        with patch("apps.payments.services._api", return_value={"id": 1, "status": "refunded"}) as api:
            first = refund_payment(transaction)
            second = refund_payment(transaction)
        self.assertEqual(api.call_count, 1)
        self.assertEqual(first.status, PaymentTransaction.STATUS_REFUNDED)
        self.assertEqual(second.pk, first.pk)

    def test_partial_then_full_refund_is_not_double_counted(self):
        from .services import refund_payment

        self.order.paid_at = timezone.now()
        self.order.save(update_fields=["paid_at"])
        transaction = PaymentTransaction.objects.create(
            order=self.order, provider=PaymentTransaction.PROVIDER_MERCADOPAGO,
            payment_id="557", status=PaymentTransaction.STATUS_APPROVED,
            amount=Decimal("600.00"),
        )
        with patch("apps.payments.services._api", return_value={"id": 900}) as api:
            refund_payment(transaction, amount=Decimal("300.00"), reference="ref-1")
            refund_payment(transaction, amount=Decimal("300.00"), reference="ref-1")
            transaction.refresh_from_db()
            self.assertEqual(transaction.refunded_amount, Decimal("300.00"))
            self.assertEqual(transaction.status, PaymentTransaction.STATUS_APPROVED)
            self.assertEqual(api.call_count, 1)

            refund_payment(transaction, amount=Decimal("300.00"))
        transaction.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(transaction.refunded_amount, Decimal("600.00"))
        self.assertEqual(transaction.status, PaymentTransaction.STATUS_REFUNDED)
        self.assertIsNone(self.order.paid_at)

    def test_refund_rejects_pending_payment(self):
        from .services import refund_payment

        transaction = PaymentTransaction.objects.create(
            order=self.order,
            provider=PaymentTransaction.PROVIDER_MERCADOPAGO,
            payment_id="556",
            status=PaymentTransaction.STATUS_PENDING,
            amount=Decimal("120.00"),
        )
        with self.assertRaises(ValueError):
            refund_payment(transaction)
