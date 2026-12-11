"""Testes do núcleo."""

from django.test import TestCase

from .audit import log_action
from .models import AppSetting, AuditLog, TimeStampedModel, User
from .utils import format_brl, money, unique_slug
from .validators import validate_cep, validate_future_date, validate_phone


class UserModelTests(TestCase):
    def test_create_user_normalizes_email(self):
        user = User.objects.create_user(
            email="FRAN@EXAMPLE.COM", password="senha-segura-123", name="Fran"
        )
        self.assertEqual(user.email, "FRAN@example.com")
        self.assertTrue(user.check_password("senha-segura-123"))
        self.assertFalse(user.is_staff)

    def test_create_superuser(self):
        admin_user = User.objects.create_superuser(
            email="admin@example.com", password="senha-segura-123", name="Admin"
        )
        self.assertTrue(admin_user.is_staff)
        self.assertTrue(admin_user.is_superuser)

    def test_create_user_requires_email(self):
        with self.assertRaises(ValueError):
            User.objects.create_user(email="", password="x", name="Sem email")


class AbstractModelTests(TestCase):
    def test_timestamped_model_is_abstract(self):
        self.assertTrue(TimeStampedModel._meta.abstract)


class UtilsTests(TestCase):
    def test_money_rounding(self):
        self.assertEqual(money("10,005"), money("10.01"))
        self.assertEqual(money("R$ 1.234,56"), money("1234.56"))

    def test_format_brl(self):
        self.assertIn("R$", format_brl("10"))

    def test_unique_slug(self):
        from apps.website.models import HomeContent

        first = unique_slug(HomeContent, "Bolo de Chocolate")
        self.assertEqual(first, "bolo-de-chocolate")
        HomeContent.objects.create(slug=first, title="Teste", subtitle="Teste", headline="Teste")
        second = unique_slug(HomeContent, "Bolo de Chocolate")
        self.assertEqual(second, "bolo-de-chocolate-1")


class ValidatorTests(TestCase):
    def test_phone(self):
        self.assertEqual(validate_phone("(11) 99999-9999"), "(11) 99999-9999")
        from django.core.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            validate_phone("123")

    def test_cep(self):
        from django.core.exceptions import ValidationError

        self.assertEqual(validate_cep("01310-100"), "01310-100")
        with self.assertRaises(ValidationError):
            validate_cep("123")

    def test_future_date(self):
        from datetime import date, timedelta

        from django.core.exceptions import ValidationError

        self.assertEqual(validate_future_date(date.today() + timedelta(days=1)).day,
                         (date.today() + timedelta(days=1)).day)
        with self.assertRaises(ValidationError):
            validate_future_date(date.today() - timedelta(days=1))


class AuditTests(TestCase):
    def test_login_is_logged(self):
        User.objects.create_user(email="audit@example.com", password="senha-segura-123", name="Audit")
        self.client.login(username="audit@example.com", password="senha-segura-123")
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.ACTION_LOGIN).exists())

    def test_log_action_is_safe_and_records_data(self):
        log_action(None, AuditLog.ACTION_OTHER, changes={"key": "valor"})
        log = AuditLog.objects.get()
        self.assertEqual(log.changes, {"key": "valor"})
        self.assertIsNone(log.user)

    def test_app_setting(self):
        AppSetting.objects.create(key="agent/name", value="Fran", is_active=True)
        self.assertEqual(AppSetting.get("agent/name"), "Fran")
        self.assertEqual(AppSetting.get("inexistente", "padrao"), "padrao")
