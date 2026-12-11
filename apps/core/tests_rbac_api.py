"""Testes de RBAC nas APIs administrativas."""

from django.contrib.auth.models import Permission
from django.test import TestCase

from apps.core.models import User

PROTECTED = [
    ("/api/v1/auditoria/", "core.view_auditlog"),
    ("/api/v1/pedidos/", "orders.view_order"),
    ("/api/v1/clientes/", "customers.view_customer"),
    ("/api/v1/financeiro/resumo/", "finance.view_expense"),
]


class ApiRbacTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(
            email="staff@example.com", password="senha-segura-123",
            name="Staff", is_staff=True,
        )
        self.customer = User.objects.create_user(
            email="cliente@example.com", password="senha-segura-123", name="Cliente"
        )
        self.superuser = User.objects.create_superuser(
            email="root@example.com", password="senha-segura-123", name="Root"
        )

    def test_anonymous_and_customer_are_denied(self):
        for url, _ in PROTECTED:
            self.assertIn(self.client.get(url).status_code, (401, 403), url)
            self.client.force_login(self.customer)
            self.assertEqual(self.client.get(url).status_code, 403, url)
            self.client.logout()

    def test_staff_without_permission_is_denied(self):
        self.client.force_login(self.staff)
        for url, _ in PROTECTED:
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_staff_with_permission_is_allowed(self):
        for url, codename in PROTECTED:
            app_label, name = codename.split(".")
            permission = Permission.objects.get(codename=name, content_type__app_label=app_label)
            self.staff.user_permissions.add(permission)
        self.client.force_login(self.staff)
        for url, _ in PROTECTED:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_superuser_is_allowed(self):
        self.client.force_login(self.superuser)
        for url, _ in PROTECTED:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_read_only_views_reject_writes(self):
        self.client.force_login(self.superuser)
        for url, _ in PROTECTED:
            for method in ("post", "put", "patch", "delete"):
                response = getattr(self.client, method)(url, data={}, content_type="application/json")
                self.assertEqual(response.status_code, 405, f"{method.upper()} {url}")
