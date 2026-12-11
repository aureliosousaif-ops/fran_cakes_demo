"""Testes do site público."""

from django.test import TestCase
from django.urls import reverse

from apps.core.templatetags.fran_filters import sanitize_legal_html

from .models import HomeContent, LegalPage


class HomePageTests(TestCase):
    def test_home_returns_200_and_uses_base_template(self):
        response = self.client.get(reverse("website:home"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "website/home.html")
        self.assertContains(response, "Fran Menezes")

    def test_no_invented_contact_info(self):
        """Contatos não fornecidos pelo cliente não devem aparecer como reais."""
        response = self.client.get(reverse("website:home"))
        self.assertNotContains(response, "(11) 99999-9999")

    def test_home_content_is_visible_when_active(self):
        HomeContent.objects.create(
            title="Início",
            slug="inicio",
            headline="Doces feitos com carinho",
            subtitle="Conteúdo real cadastrado no painel.",
        )
        response = self.client.get(reverse("website:home"))
        self.assertContains(response, "Conteúdo real cadastrado no painel.")


class IntroTests(TestCase):
    def test_intro_appears_once_per_session(self):
        response = self.client.get(reverse("website:home"))
        self.assertContains(response, "data-intro")
        self.assertContains(response, "Entrar na doceria")

        self.client.get(reverse("website:intro_complete"))
        response = self.client.get(reverse("website:home"))
        self.assertNotContains(response, "data-intro")

    def test_intro_can_be_repeated(self):
        self.client.get(reverse("website:intro_complete"))
        self.client.get(reverse("website:intro_repeat"))
        response = self.client.get(reverse("website:home"))
        self.assertContains(response, "data-intro")

    def test_intro_has_working_skip_link(self):
        response = self.client.get(reverse("website:home"))
        self.assertContains(response, "Pular introdução")
        self.assertContains(response, reverse("website:intro_complete"))

    def test_intro_builds_cake_with_independent_elements(self):
        response = self.client.get(reverse("website:home"))
        self.assertContains(response, "data-intro-sponge=\"1\"")
        self.assertContains(response, "data-intro-sponge=\"2\"")
        self.assertContains(response, "data-intro-filling")
        self.assertContains(response, "data-intro-coat")
        self.assertContains(response, "data-intro-ganache")
        self.assertContains(response, "data-intro-spatula")
        self.assertContains(response, "data-intro-piping")
        self.assertContains(response, "data-intro-rosette")
        self.assertContains(response, "data-intro-fruit")
        self.assertContains(response, "data-intro-flower")
        self.assertContains(response, "data-intro-camera")
        self.assertContains(response, "data-intro-scene=\"cake\"")
        self.assertContains(response, "data-intro-scene=\"brand\"")
        self.assertContains(response, "intro-active")

    def test_intro_removes_body_class_after_completion(self):
        self.client.get(reverse("website:intro_complete"))
        response = self.client.get(reverse("website:home"))
        self.assertNotContains(response, "intro-active")

    def test_intro_does_not_use_photographs(self):
        """A intro é construída em SVG/CSS; as fotos reais ficam para o site."""
        response = self.client.get(reverse("website:home"))
        self.assertNotContains(response, "intro-cake-hero.webp")
        self.assertNotContains(response, "intro-cake-layer")
        self.assertContains(response, "intro-silk")
        self.assertContains(response, "intro-bokeh")
        self.assertContains(response, "intro-crumb")
        self.assertContains(response, "intro-sparkle")
        self.assertContains(response, "data-intro-bloom")
        self.assertContains(response, "data-intro-skip")
        self.assertContains(response, "Pular introdução")

    def test_intro_script_respects_motion_and_does_not_reload(self):
        from pathlib import Path

        from django.conf import settings

        script = (Path(settings.BASE_DIR) / "static" / "js" / "intro.js").read_text(encoding="utf-8")
        self.assertIn("prefers-reduced-motion", script)
        self.assertIn("Escape", script)
        self.assertNotIn("location.reload", script)
        self.assertNotIn("window.location =", script)


class LegalPageSecurityTests(TestCase):
    def test_malicious_content_is_sanitized(self):
        LegalPage.objects.update_or_create(
            slug="privacidade",
            defaults={
                "title": "Privacidade",
                "content": (
                    '<p class="ok">Texto legítimo</p>'
                    '<script>alert(1)</script>'
                    '<img src=x onerror="alert(2)">'
                    '<a href="javascript:alert(3)">clique</a>'
                    '<a href="https://exemplo.com">site</a>'
                ),
                "is_active": True,
            },
        )
        response = self.client.get(reverse("website:privacy"))
        html = response.content.decode()
        self.assertContains(response, "Texto legítimo")
        self.assertNotIn("<script>", html)
        self.assertNotIn("onerror", html)
        self.assertNotIn("javascript:", html)
        self.assertIn('href="https://exemplo.com"', html)

    def test_sanitizer_preserves_allowed_formatting(self):
        result = sanitize_legal_html("<h2>Título</h2><p><strong>Negrito</strong></p>")
        self.assertEqual(result, "<h2>Título</h2><p><strong>Negrito</strong></p>")


class LegalAndSeoTests(TestCase):
    def test_legal_pages_are_rendered(self):
        for url in [reverse("website:privacy"), reverse("website:terms")]:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "LGPD" if "privacidade" in url else "Encomendas")

    def test_robots_and_sitemap(self):
        self.assertEqual(self.client.get(reverse("website:robots")).status_code, 200)
        sitemap = self.client.get(reverse("website:sitemap"))
        self.assertEqual(sitemap.status_code, 200)
        self.assertIn(b"urlset", sitemap.content)

    def test_footer_links_are_real(self):
        response = self.client.get(reverse("website:home"))
        self.assertContains(response, reverse("website:privacy"))
        self.assertContains(response, reverse("website:terms"))
        self.assertContains(response, reverse("website:intro_repeat"))


class StorefrontMediaTests(TestCase):
    def test_home_uses_real_photographs_when_available(self):
        from apps.website.models import HomeContent

        HomeContent.objects.create(
            title="Início",
            slug="inicio",
            hero_image="website/hero/destaque-bolo.webp",
            story_image="website/sobre/doceria-parede-coracoes.webp",
            is_active=True,
        )
        response = self.client.get(reverse("website:home"))
        self.assertContains(response, "website/hero/destaque-bolo.webp")
        self.assertContains(response, "website/sobre/doceria-parede-coracoes.webp")
        self.assertContains(response, "hero-photo")

    def test_gallery_has_filters_and_lightbox_navigation(self):
        from apps.marketing.models import GalleryCategory, GalleryImage

        category = GalleryCategory.objects.create(name="Bolos", slug="bolos")
        GalleryImage.objects.create(
            title="Bolo real", image="galeria/bolo.webp", category=category, position=0
        )
        response = self.client.get(reverse("website:home"))
        self.assertContains(response, "data-gallery-filter=\"bolos\"")
        self.assertContains(response, "data-gallery-card")
        self.assertContains(response, "data-lightbox-prev")
        self.assertContains(response, "data-lightbox-next")
        self.assertContains(response, "data-lightbox-counter")
