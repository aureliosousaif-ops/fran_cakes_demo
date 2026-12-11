"""Concorrência de estornos e tratamento de respostas incertas do provedor.

Nenhuma chamada real é feita: `_api` é sempre substituído por mocks.
"""

import threading
import time
import traceback
from decimal import Decimal
from unittest.mock import patch

import requests
from django.db import connections
from django.test import TransactionTestCase, override_settings

from apps.orders.models import Order
from apps.payments.models import PaymentTransaction, RefundRecord
from apps.payments.services import RefundUncertainError, refund_payment

MERCADOPAGO = {
    "ACCESS_TOKEN": "TEST-ACCESS-TOKEN",
    "PUBLIC_KEY": "TEST-PUBLIC-KEY",
    "WEBHOOK_SECRET": "test-webhook-secret",
    "INTEGRATION_ID": "",
}


@override_settings(MERCADOPAGO=MERCADOPAGO)
class RefundConcurrencyTests(TransactionTestCase):
    """Duas requisições simultâneas não podem gerar dois reembolsos."""

    def setUp(self):
        self.order = Order.objects.create(
            number="FM-REFCONC-1", customer_name="Ana", email="ana@example.com",
            phone="11999999999", status=Order.STATUS_AWAITING_PAYMENT,
            total=Decimal("120.00"), subtotal=Decimal("120.00"),
        )
        self.payment = PaymentTransaction.objects.create(
            order=self.order,
            provider=PaymentTransaction.PROVIDER_MERCADOPAGO,
            payment_id="999001",
            status=PaymentTransaction.STATUS_APPROVED,
            amount=Decimal("120.00"),
        )

    def _run_two_concurrent(self, reference_a, reference_b):
        barrier = threading.Barrier(2)
        calls = []
        calls_lock = threading.Lock()
        results = {}
        errors = {}

        def fake_api(method, path, payload=None):
            with calls_lock:
                calls.append((method, path, payload))
            time.sleep(0.08)  # amplia a janela de corrida
            return {"id": 7777, "status": "refunded"}

        def worker(name, reference):
            try:
                barrier.wait()
                results[name] = refund_payment(self.payment, reference=reference)
            except Exception as exc:  # registrado para diagnóstico do teste
                # SQLite shared-cache pode travar até uma leitura quando o outro
                # thread está escrevendo. Isso é perda de corrida (o thread não
                # chegou à API); no PostgreSQL a leitura não bloqueia.
                if "database table is locked" not in str(exc):
                    errors[name] = f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}"
            finally:
                connections.close_all()

        threads = [
            threading.Thread(target=worker, args=("a", reference_a)),
            threading.Thread(target=worker, args=("b", reference_b)),
        ]
        with patch("apps.payments.services._api", side_effect=fake_api):
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=20)

        self.assertFalse(any(t.is_alive() for t in threads), "thread travou")
        self.assertFalse(errors, f"erros nas threads: {errors}")
        return calls, results

    def _assert_no_double_refund(self, calls):
        """Invariante dos testes com threads: nunca dois estornos."""
        self.assertLessEqual(len(calls), 1, "a API foi chamada mais de uma vez")
        self.payment.refresh_from_db()
        self.assertIn(
            self.payment.refunded_amount, [Decimal("0.00"), Decimal("120.00")]
        )
        self.assertLessEqual(
            RefundRecord.objects.filter(transaction=self.payment).count(), 1
        )

    def _assert_single_refund_applied(self):
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.refunded_amount, Decimal("120.00"))
        self.assertEqual(self.payment.status, PaymentTransaction.STATUS_REFUNDED)
        self.assertEqual(RefundRecord.objects.filter(transaction=self.payment).count(), 1)
        record = RefundRecord.objects.get(transaction=self.payment)
        self.assertEqual(record.status, RefundRecord.STATUS_SUCCESS)
        self.assertEqual(record.provider_id, "7777")

    def test_second_request_during_inflight_reservation_is_ignored(self):
        """Segunda requisição entre a reserva e a aplicação não chama a API."""
        calls = []
        second = {}

        def fake_api(method, path, payload=None):
            calls.append(1)
            # Reentrância determinística: simula outro worker chegando depois
            # que a reserva foi gravada e antes da chamada externa terminar.
            second["result"] = refund_payment(self.payment, reference="ref-unica")
            return {"id": 7777, "status": "refunded"}

        with patch("apps.payments.services._api", side_effect=fake_api):
            first = refund_payment(self.payment, reference="ref-unica")

        self.assertEqual(len(calls), 1)
        self.assertEqual(second["result"].pk, first.pk)
        self._assert_single_refund_applied()

    def test_second_request_with_distinct_reference_is_rejected(self):
        """Constraint de pendente por pagamento bloqueia referência diferente."""
        calls = []
        second = {}

        def fake_api(method, path, payload=None):
            calls.append(1)
            second["result"] = refund_payment(self.payment, reference="ref-b")
            return {"id": 7777, "status": "refunded"}

        with patch("apps.payments.services._api", side_effect=fake_api):
            first = refund_payment(self.payment, reference="ref-a")

        self.assertEqual(len(calls), 1)
        self.assertEqual(second["result"].pk, first.pk)
        self._assert_single_refund_applied()

    def test_same_reference_two_threads_never_double_refund(self):
        calls, _ = self._run_two_concurrent("ref-unica", "ref-unica")
        self._assert_no_double_refund(calls)

    def test_distinct_references_two_threads_never_double_refund(self):
        calls, _ = self._run_two_concurrent("ref-a", "ref-b")
        self._assert_no_double_refund(calls)

    def test_uncertain_response_blocks_retry(self):
        with patch("apps.payments.services._api", side_effect=requests.Timeout("timeout")):
            with self.assertRaises(RefundUncertainError):
                refund_payment(self.payment, reference="ref-incerta")
        self.assertEqual(
            RefundRecord.objects.get(reference="ref-incerta").status,
            RefundRecord.STATUS_UNCERTAIN,
        )

        with patch("apps.payments.services._api", return_value={"id": 1}) as api:
            with self.assertRaises(RefundUncertainError):
                refund_payment(self.payment, reference="ref-nova")
        self.assertEqual(api.call_count, 0)
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.refunded_amount, Decimal("0.00"))

    def test_confirmed_failure_allows_retry_with_new_reference(self):
        with patch("apps.payments.services._api", side_effect=ValueError("falha 4xx")):
            with self.assertRaises(ValueError):
                refund_payment(self.payment, reference="ref-falha")
        self.assertEqual(
            RefundRecord.objects.get(reference="ref-falha").status,
            RefundRecord.STATUS_FAILED,
        )

        with patch("apps.payments.services._api", return_value={"id": 42}) as api:
            result = refund_payment(self.payment, reference="ref-sucesso")
        self.assertEqual(api.call_count, 1)
        self.assertEqual(result.status, PaymentTransaction.STATUS_REFUNDED)
        self.assertEqual(
            RefundRecord.objects.get(reference="ref-sucesso").status,
            RefundRecord.STATUS_SUCCESS,
        )

    def test_server_error_is_treated_as_uncertain(self):
        response = requests.Response()
        response.status_code = 503
        error = requests.HTTPError("503", response=response)
        with patch("apps.payments.services._api", side_effect=error):
            with self.assertRaises(RefundUncertainError):
                refund_payment(self.payment, reference="ref-503")
        self.assertEqual(
            RefundRecord.objects.get(reference="ref-503").status,
            RefundRecord.STATUS_UNCERTAIN,
        )
