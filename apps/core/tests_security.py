"""Verificações finais de segurança, SEO, healthcheck e backup."""

import gzip
import tempfile
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.test import Client, TestCase, override_settings

from apps.catalog.models import Product


class SecurityHeaderTests(TestCase):
    def test_security_headers_are_present(self):
        response = self.client.get("/")
        csp = response["Content-Security-Policy"]
        self.assertIn("script-src 'self'", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertIn("strict-origin-when-cross-origin", response["Referrer-Policy"])
        self.assertIn("camera=()", response["Permissions-Policy"])

    def test_csrf_is_enforced_on_state_changing_endpoints(self):
        product = Product.objects.create(name="Produto CSRF", slug="produto-csrf", price=Decimal("50"))
        client = Client(enforce_csrf_checks=True)
        response = client.post(f"/carrinho/adicionar/{product.pk}/", {"quantity": "1"})
        self.assertEqual(response.status_code, 403)

    def test_healthcheck_checks_database(self):
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["db"], "up")


@override_settings(BRAND={**settings.BRAND, "site_url": "https://exemplo.com.br"})
class SeoTests(TestCase):
    def setUp(self):
        self.product = Product.objects.create(
            name="Bolo SEO", slug="bolo-seo", price=Decimal("90.00"), is_available=True
        )

    def test_structured_data_on_home(self):
        response = self.client.get("/")
        self.assertIn("application/ld+json", response.content.decode())
        self.assertIn("Bakery", response.content.decode())

    def test_structured_data_on_product(self):
        response = self.client.get(self.product.get_absolute_url())
        html = response.content.decode()
        self.assertIn("application/ld+json", html)
        self.assertIn("Product", html)
        self.assertIn("BRL", html)
        self.assertIn("https://exemplo.com.br", html)  # OG image absoluta

    def test_sitemap_includes_products_and_categories(self):
        response = self.client.get("/sitemap.xml")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"/produto/bolo-seo/", response.content)
        self.assertIn(b"categoria=bolos-de-chocolate", response.content)

    def test_robots_has_sitemap(self):
        response = self.client.get("/robots.txt")
        self.assertIn(b"Sitemap: https://exemplo.com.br/sitemap.xml", response.content)


class BrandContrastTests(TestCase):
    @staticmethod
    def _ratio(rgb1, rgb2):
        def lum(rgb):
            channels = []
            for value in rgb:
                value = value / 255
                channels.append(value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4)
            return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]
        a, b = sorted([lum(rgb1), lum(rgb2)], reverse=True)
        return (a + 0.05) / (b + 0.05)

    def test_primary_button_and_eyebrow_meet_wcag_aa(self):
        import re
        from pathlib import Path

        from django.conf import settings

        css = (Path(settings.BASE_DIR) / "static" / "src" / "input.css").read_text(encoding="utf-8")
        tokens = dict(re.findall(r"--(brand-[\w-]+):\s*([\d\s]+);", css))
        cream = tuple(int(v) for v in tokens["brand-cream"].split())
        for name in ["brand-rose-aa", "brand-rose-aa-hover"]:
            color = tuple(int(v) for v in tokens[name].split())
            self.assertGreaterEqual(self._ratio(color, cream), 4.5, name)


class CompiledCssTests(TestCase):
    def test_recipe_form_grid_rule_is_compiled(self):
        from pathlib import Path

        from django.conf import settings

        css = (Path(settings.BASE_DIR) / "static" / "dist" / "app.css").read_text(encoding="utf-8")
        self.assertIn("grid-template-columns:2fr 1fr 2fr auto", css)


class LoginRateLimitSpoofTests(TestCase):
    @override_settings(LOGIN_MAX_ATTEMPTS=2, LOGIN_LOCKOUT_SECONDS=60,
                       TRUST_X_FORWARDED_FOR=False, TRUSTED_PROXY_IPS=[])
    def test_forwarded_for_header_cannot_reset_attempts(self):
        from django.core.cache import cache

        cache.clear()
        for index in range(3):
            response = self.client.post(
                "/conta/entrar/",
                {"username": "vitima@example.com", "password": "errada"},
                HTTP_X_FORWARDED_FOR=f"10.0.0.{index}",
            )
            if index == 2:
                self.assertContains(response, "Muitas tentativas")
        cache.clear()


class AuditIpTests(TestCase):
    @override_settings(TRUST_X_FORWARDED_FOR=True, TRUSTED_PROXY_IPS=["10.0.0.1"])
    def test_trusted_proxy_does_not_trust_client_spoofed_ip(self):
        from django.test import RequestFactory

        from apps.core.audit import client_ip

        request = RequestFactory().get("/", REMOTE_ADDR="10.0.0.1")
        # Cliente forjou o primeiro valor; o proxy acrescentou o IP real.
        request.META["HTTP_X_FORWARDED_FOR"] = "1.2.3.4, 10.0.0.5"
        self.assertEqual(client_ip(request), "10.0.0.5")


class ImageUploadSecurityTests(TestCase):
    def test_fake_image_is_rejected(self):
        from django.core.exceptions import ValidationError
        from django.core.files.uploadedfile import SimpleUploadedFile

        from .image_validators import validate_secure_image

        upload = SimpleUploadedFile("fake.jpg", b"not really an image", content_type="image/jpeg")
        with self.assertRaises(ValidationError):
            validate_secure_image(upload)

    def test_real_image_is_accepted(self):
        import io

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        from .image_validators import validate_secure_image

        buffer = io.BytesIO()
        Image.new("RGB", (8, 8), (200, 128, 144)).save(buffer, format="PNG")
        upload = SimpleUploadedFile("bolo.png", buffer.getvalue(), content_type="image/png")
        validate_secure_image(upload)

    def test_extension_whitelist(self):
        from django.core.exceptions import ValidationError
        from django.core.files.uploadedfile import SimpleUploadedFile

        from .image_validators import validate_secure_image

        upload = SimpleUploadedFile("bolo.exe", b"malicioso", content_type="application/octet-stream")
        with self.assertRaises(ValidationError):
            validate_secure_image(upload)


class LoginRateLimitTests(TestCase):
    @override_settings(LOGIN_MAX_ATTEMPTS=2, LOGIN_LOCKOUT_SECONDS=60)
    def test_repeated_failures_are_blocked(self):
        from django.core.cache import cache

        cache.clear()
        for _ in range(2):
            self.client.post("/conta/entrar/", {"username": "ninguém@example.com", "password": "errada"})
        response = self.client.post(
            "/conta/entrar/", {"username": "ninguém@example.com", "password": "errada"}
        )
        self.assertContains(response, "Muitas tentativas")
        cache.clear()


class BackupCommandTests(TestCase):
    def test_sqlite_backup_is_created_and_gzipped(self):
        with tempfile.TemporaryDirectory() as directory:
            call_command("backup_db", output_dir=directory, keep=7)
            # Engine-agnóstico: SQLite gera .sqlite3.gz e PostgreSQL gera .sql.gz.
            files = list(Path(directory).glob("fran-*.gz"))
            self.assertEqual(len(files), 1)
            with gzip.open(files[0], "rb") as handle:
                content = handle.read()
            self.assertTrue(content)
            if files[0].name.endswith(".sqlite3.gz"):
                self.assertTrue(
                    content.startswith(b"SQLite format 3") or content.lstrip().startswith(b"["),
                    "Backup SQLite inválido",
                )
            else:
                self.assertTrue(
                    content.lstrip().startswith((b"--", b"CREATE", b"SET")),
                    "Backup PostgreSQL inválido",
                )
