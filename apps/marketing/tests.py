"""Testes dos conteúdos de marketing."""

from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import Product

from .models import Campaign, GalleryImage, ProductReview, Testimonial


class MarketingTests(TestCase):
    def test_demo_testimonial_is_labelled(self):
        Testimonial.objects.create(
            name="Exemplo",
            comment="Depoimento de demonstração.",
            rating=5,
            is_demo=True,
        )
        response = self.client.get(reverse("website:home"))
        self.assertContains(response, "Depoimento de demonstração.")
        self.assertContains(response, "Demonstração")

    def test_no_testimonials_by_default(self):
        response = self.client.get(reverse("website:home"))
        self.assertNotContains(response, "Depoimentos")

    def test_gallery_requires_active_images(self):
        GalleryImage.objects.create(title="Bolo", image="galeria/teste.svg", is_active=False)
        response = self.client.get(reverse("website:home"))
        self.assertNotContains(response, "Nossa vitrine")


class CampaignTests(TestCase):
    def test_active_campaign_products(self):
        now = timezone.now()
        product = Product.objects.create(
            name="Bolo campanha", slug="bolo-campanha", price=Decimal("50.00"), is_available=True
        )
        campaign = Campaign.objects.create(
            name="Semana doce", slug="semana-doce",
            starts_at=now - timedelta(days=1), ends_at=now + timedelta(days=1),
            discount_value=Decimal("10"),
        )
        campaign.products.add(product)
        self.assertIn(product, Campaign.active_products())

        campaign.ends_at = now - timedelta(days=1)
        campaign.save(update_fields=["ends_at"])
        self.assertNotIn(product, Campaign.active_products())


class ProductReviewModelTests(TestCase):
    def test_review_model_fields(self):
        review = ProductReview(rating=5, comment="Ótimo", is_verified_purchase=True, is_approved=True)
        self.assertEqual(review.rating, 5)
        self.assertTrue(review.is_verified_purchase)
        self.assertTrue(review.is_approved)
