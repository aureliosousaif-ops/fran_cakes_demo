"""Testes da área do cliente, avaliações e privacidade (LGPD)."""

from decimal import Decimal

from django.core import mail
from django.test import TestCase
from django.urls import reverse

from apps.catalog.models import Product
from apps.core.models import User
from apps.customers.models import Customer
from apps.marketing.models import ProductReview
from apps.orders.models import Order, OrderItem

from .models import Address, Consent, Favorite
from .services import anonymize_user, export_user_data


class AccountBase(TestCase):
    def make_user(self, email="cliente@example.com", name="Cliente Teste", password="SenhaSegura123"):
        return User.objects.create_user(email=email, name=name, password=password)

    def make_customer(self, user, email=None):
        return Customer.objects.create(
            user=user,
            name=user.name,
            email=email or user.email,
            phone="11999999999",
        )

    def make_order(self, customer, product, status=Order.STATUS_COMPLETED):
        order = Order.objects.create(
            number=Order.generate_number(),
            customer=customer,
            customer_name=customer.name,
            email=customer.email,
            phone=customer.phone,
            delivery_mode=Order.DELIVERY_PICKUP,
            payment_method=Order.PAYMENT_PIX,
            subtotal=Decimal("100.00"),
            discount=Decimal("0.00"),
            delivery_fee=Decimal("0.00"),
            total=Decimal("100.00"),
            status=status,
        )
        OrderItem.objects.create(
            order=order,
            product=product,
            product_name=product.name,
            product_slug=product.slug,
            quantity=1,
            unit_price=Decimal("100.00"),
            line_total=Decimal("100.00"),
        )
        return order


class RegistrationAndAccessTests(AccountBase):
    def test_registration_creates_user_customer_and_consent(self):
        response = self.client.post(reverse("accounts:register"), {
            "name": "Maria Silva",
            "email": "maria@example.com",
            "phone": "11988887777",
            "password1": "SenhaSegura123",
            "password2": "SenhaSegura123",
            "accept_terms": "on",
        })
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(email="maria@example.com")
        self.assertEqual(user.customer_profile.name, "Maria Silva")
        self.assertTrue(Consent.objects.filter(user=user, kind="terms", accepted=True).exists())

    def test_login_and_logout(self):
        self.make_user()
        self.assertTrue(self.client.login(email="cliente@example.com", password="SenhaSegura123"))
        self.assertEqual(self.client.get(reverse("accounts:dashboard")).status_code, 200)
        self.client.post(reverse("accounts:logout"))
        response = self.client.get(reverse("accounts:dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/conta/entrar/", response["Location"])

    def test_password_reset_sends_email(self):
        self.make_user()
        response = self.client.post(reverse("accounts:password_reset"), {"email": "cliente@example.com"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Fran Menezes", mail.outbox[0].subject)

    def test_customer_cannot_access_admin_panel(self):
        user = self.make_user()
        self.client.force_login(user)
        response = self.client.get(reverse("admin_panel:dashboard"))
        self.assertEqual(response.status_code, 403)

    def test_account_pages_require_login(self):
        for name in ["dashboard", "order_list", "favorite_list", "points", "privacy"]:
            response = self.client.get(reverse(f"accounts:{name}"))
            self.assertEqual(response.status_code, 302, name)


class CustomerDataTests(AccountBase):
    def setUp(self):
        self.user = self.make_user()
        self.customer = self.make_customer(self.user)
        self.client.force_login(self.user)

    def test_profile_update(self):
        response = self.client.post(reverse("accounts:profile"), {
            "name": "Cliente Atualizado", "email": self.user.email, "phone": "11977776666",
        })
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertEqual(self.user.name, "Cliente Atualizado")
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.phone, "11977776666")

    def test_address_crud(self):
        response = self.client.post(reverse("accounts:address_create"), {
            "label": "Casa", "recipient": "Cliente Teste", "phone": "11999999999",
            "cep": "01310-100", "address": "Rua A, 100", "complement": "",
            "city": "São Paulo", "state": "sp", "is_default": "on",
        })
        self.assertEqual(response.status_code, 302)
        address = Address.objects.get(user=self.user)
        self.assertEqual(address.state, "SP")
        self.assertTrue(address.is_default)
        self.assertEqual(self.client.get(reverse("accounts:address_list")).status_code, 200)

    def test_favorite_is_unique(self):
        product = Product.objects.create(name="Bolo", slug="bolo", price=Decimal("80.00"))
        url = reverse("accounts:toggle_favorite", args=[product.pk])
        self.client.post(url)
        self.assertEqual(Favorite.objects.filter(user=self.user, product=product).count(), 1)
        self.client.post(url)
        self.assertFalse(Favorite.objects.filter(user=self.user, product=product).exists())

    def test_order_isolation_between_customers(self):
        other_user = self.make_user("outro@example.com", "Outro Cliente")
        other_customer = self.make_customer(other_user)
        product = Product.objects.create(name="Bolo", slug="bolo", price=Decimal("80.00"))
        other_order = self.make_order(other_customer, product)

        response = self.client.get(reverse("accounts:order_detail", args=[other_order.token]))
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse("accounts:order_list"))

    def test_own_order_is_visible(self):
        product = Product.objects.create(name="Bolo", slug="bolo", price=Decimal("80.00"))
        order = self.make_order(self.customer, product)
        response = self.client.get(reverse("accounts:order_detail", args=[order.token]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, order.number)


class PrivacyTests(AccountBase):
    def setUp(self):
        self.user = self.make_user()
        self.customer = self.make_customer(self.user)
        self.product = Product.objects.create(name="Bolo", slug="bolo", price=Decimal("80.00"))
        self.order = self.make_order(self.customer, self.product)
        self.client.force_login(self.user)

    def test_export_contains_personal_data(self):
        response = self.client.get(reverse("accounts:export_data"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json; charset=utf-8")
        self.assertIn(b"cliente@example.com", response.content)
        self.assertIn(self.order.number.encode(), response.content)

    def test_anonymize_preserves_order_total_and_removes_contacts(self):
        total = self.order.total
        anonymize_user(self.user)
        self.user.refresh_from_db()
        self.order.refresh_from_db()
        self.assertFalse(self.user.is_active)
        self.assertIn("anonimizado", self.user.email)
        self.assertEqual(self.order.total, total)
        self.assertEqual(self.order.customer_name, "Cliente anonimizado")
        self.assertIn("anonimizado", self.order.email)

    def test_delete_requires_confirmation(self):
        response = self.client.post(reverse("accounts:delete_data"), {"confirm": "errado"})
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)

    def test_marketing_consent_updates_customer_audience(self):
        url = reverse("accounts:update_consent", args=["marketing"])
        self.client.post(url, {"accepted": "on"})
        self.assertTrue(Consent.objects.get(user=self.user, kind="marketing").accepted)
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.accepts_marketing)

        self.client.post(url, {})
        self.assertFalse(Consent.objects.get(user=self.user, kind="marketing").accepted)
        self.customer.refresh_from_db()
        self.assertFalse(self.customer.accepts_marketing)

    def test_non_marketing_consent_does_not_touch_customer(self):
        self.customer.accepts_marketing = True
        self.customer.save(update_fields=["accepts_marketing"])
        self.client.post(reverse("accounts:update_consent", args=["terms"]), {})
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.accepts_marketing)


class ReviewTests(AccountBase):
    def setUp(self):
        self.user = self.make_user()
        self.customer = self.make_customer(self.user)
        self.product = Product.objects.create(name="Bolo", slug="bolo", price=Decimal("80.00"))
        self.order = self.make_order(self.customer, self.product)
        self.client.force_login(self.user)

    def test_review_of_purchased_product_is_verified(self):
        response = self.client.post(reverse("accounts:review_create", args=[self.product.pk]), {
            "rating": "5", "comment": "Bolo excelente, muito saboroso!",
        })
        self.assertEqual(response.status_code, 302)
        review = ProductReview.objects.get(user=self.user)
        self.assertTrue(review.is_verified_purchase)
        self.assertFalse(review.is_approved)

    def test_review_without_purchase_is_not_verified(self):
        other = Product.objects.create(name="Outro", slug="outro", price=Decimal("50.00"))
        self.client.post(reverse("accounts:review_create", args=[other.pk]), {
            "rating": "4", "comment": "Produto muito bom e bonito.",
        })
        review = ProductReview.objects.get(product=other)
        self.assertFalse(review.is_verified_purchase)

    def test_moderation_publishes_review(self):
        review = ProductReview.objects.create(
            product=self.product, customer=self.customer, user=self.user,
            rating=5, comment="Excelente!", is_verified_purchase=True,
        )
        staff = User.objects.create_superuser(email="staff@example.com", name="Staff", password="Senha12345")
        self.client.force_login(staff)
        response = self.client.post(reverse("admin_panel:review_moderate", args=[review.pk]), {
            "approved": "1", "store_response": "Obrigada!",
        })
        self.assertEqual(response.status_code, 302)
        review.refresh_from_db()
        self.assertTrue(review.is_approved)
        self.assertEqual(review.store_response, "Obrigada!")


class LoyaltyTests(AccountBase):
    def setUp(self):
        self.user = self.make_user("fiel@example.com", "Cliente Fiel")
        self.customer = self.make_customer(self.user, "fiel@example.com")
        self.product = Product.objects.create(name="Bolo", slug="bolo-fiel", price=Decimal("80.00"))

    def test_points_calculation_uses_setting(self):
        from apps.accounts.loyalty import points_for_total

        self.assertEqual(points_for_total(Decimal("100.00")), 10)
        self.assertEqual(points_for_total(Decimal("99.99")), 9)

    def test_award_is_idempotent(self):
        from apps.accounts.loyalty import award_points_for_order
        from apps.accounts.models import LoyaltyAccount, LoyaltyTransaction

        order = self.make_order(self.customer, self.product, status=Order.STATUS_CONFIRMED)
        first = award_points_for_order(order)
        second = award_points_for_order(order)
        self.assertTrue(first[0])
        self.assertFalse(second[0])
        self.assertEqual(LoyaltyTransaction.objects.filter(order=order).count(), 1)
        account = LoyaltyAccount.objects.get(user=self.user)
        self.assertEqual(account.points, 10)
        self.assertEqual(account.lifetime_points, 10)

    def test_pending_order_does_not_earn_points(self):
        from apps.accounts.loyalty import award_points_for_order

        order = self.make_order(self.customer, self.product, status=Order.STATUS_AWAITING_PAYMENT)
        awarded, points = award_points_for_order(order)
        self.assertFalse(awarded)
        self.assertEqual(points, 0)

    def test_cancel_reverses_points_once(self):
        from apps.accounts.loyalty import award_points_for_order, revoke_points_for_order
        from apps.accounts.models import LoyaltyAccount

        order = self.make_order(self.customer, self.product, status=Order.STATUS_CONFIRMED)
        award_points_for_order(order)
        first = revoke_points_for_order(order)
        second = revoke_points_for_order(order)
        self.assertTrue(first[0])
        self.assertFalse(second[0])
        account = LoyaltyAccount.objects.get(user=self.user)
        self.assertEqual(account.points, 0)
        self.assertEqual(account.lifetime_points, 10)

    def test_redeem_requires_points_and_deducts_once(self):
        from apps.accounts.loyalty import award_points_for_order, redeem_reward
        from apps.accounts.models import LoyaltyAccount, Redemption, Reward

        reward = Reward.objects.create(name="Brinde", points_cost=10)
        ok, _, _ = redeem_reward(self.user, reward)
        self.assertFalse(ok)

        order = self.make_order(self.customer, self.product, status=Order.STATUS_CONFIRMED)
        award_points_for_order(order)
        ok, _, redemption = redeem_reward(self.user, reward)
        self.assertTrue(ok)
        self.assertEqual(Redemption.objects.filter(user=self.user).count(), 1)
        account = LoyaltyAccount.objects.get(user=self.user)
        self.assertEqual(account.points, 0)
        self.assertEqual(redemption.status, Redemption.STATUS_PENDING)

    def test_rewards_page_requires_login_and_lists_redemptions(self):
        from apps.accounts.models import Redemption, Reward

        reward = Reward.objects.create(name="Brinde", points_cost=5)
        Redemption.objects.create(user=self.user, reward=reward, points_cost=5)
        self.client.force_login(self.user)
        response = self.client.get(reverse("accounts:rewards"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Brinde")


class CouponAudienceTests(AccountBase):
    def setUp(self):
        self.user = self.make_user("cupom@example.com", "Cliente Cupom")
        self.customer = self.make_customer(self.user, "cupom@example.com")

    def test_coupon_exclusive_to_customer(self):
        from apps.orders.cart import Cart
        from apps.orders.models import Coupon

        other = self.make_customer(self.make_user("outro-cupom@example.com"), "outro-cupom@example.com")
        coupon = Coupon.objects.create(code="EXCLUSIVO", type="percent", value=Decimal("10.00"), customer=other)
        request = self.client.get("/").wsgi_request
        ok, message = Cart(request).apply_coupon("EXCLUSIVO", self.customer)
        self.assertFalse(ok)
        self.assertIn("exclusivo", message)

