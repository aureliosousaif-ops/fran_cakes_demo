"""Testes de carrinho, cupons, entrega e checkout."""

from datetime import date, timedelta
from decimal import Decimal

from django.test import Client, TestCase, override_settings
from django.urls import reverse

from apps.catalog.models import (
    Category,
    OptionGroup,
    OptionValue,
    Product,
)
from apps.catalog.pricing import calculate_unit_price
from apps.core.models import User
from apps.inventory.models import Ingredient, Recipe, RecipeIngredient, StockReservation

from .cart import Cart
from .models import Coupon, Order, OrderItem, ShippingConfig
from .status_service import transition_order


class CheckoutBase(TestCase):
    def setUp(self):
        self.category = Category.objects.create(
            name="Teste checkout", slug="teste-checkout"
        )
        self.product = Product.objects.create(
            name="Bolo de teste",
            slug="bolo-de-teste",
            category=self.category,
            price=Decimal("100.00"),
            is_available=True,
            size_options="Médio",
        )
        self.group = OptionGroup.objects.create(name="Recheio", slug="recheio-teste")
        self.value = OptionValue.objects.create(
            group=self.group, name="Brigadeiro", price_delta=Decimal("15.00")
        )
        self.product.option_groups.add(self.group)
        ShippingConfig.get_solo()

    def add_to_cart(self, quantity=1, extra=None):
        data = {"option_%s" % self.group.pk: str(self.value.pk), "quantity": str(quantity)}
        if extra:
            data.update(extra)
        return self.client.post(
            reverse("orders:cart_add", args=[self.product.pk]), data,
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

    def checkout_data(self, **overrides):
        data = {
            "customer_name": "Maria Silva",
            "email": "maria@example.com",
            "phone": "(11) 99999-9999",
            "delivery_mode": "pickup",
            "payment_method": "pix",
            "accept_lgpd": "on",
            "desired_date": (date.today() + timedelta(days=3)).isoformat(),
        }
        data.update(overrides)
        return data


class PricingTests(CheckoutBase):
    def test_backend_calculates_price_from_options(self):
        self.assertEqual(calculate_unit_price(self.product.price, [
            {"value_id": self.value.pk, "delta": "15.00"}
        ]), Decimal("115.00"))

    def test_forged_price_in_post_is_ignored(self):
        self.add_to_cart(extra={"price": "0.01", "unit_price": "0.01"})
        cart = Cart(self.client.get("/").wsgi_request)
        self.assertEqual(cart.subtotal, Decimal("115.00"))

    def test_required_option_is_enforced(self):
        self.group.is_required = True
        self.group.save(update_fields=["is_required"])
        response = self.client.post(
            reverse("orders:cart_add", args=[self.product.pk]),
            {"quantity": "1"}, HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("errors", response.json())

    def test_unavailable_option_is_rejected(self):
        self.value.is_available = False
        self.value.save(update_fields=["is_available"])
        response = self.add_to_cart()
        self.assertEqual(response.status_code, 400)


class CartTests(CheckoutBase):
    def test_add_and_count(self):
        response = self.add_to_cart(quantity=2)
        self.assertEqual(response.json()["count"], 2)
        self.assertEqual(response.json()["subtotal"], "R$ 230,00")

    def test_edit_replaces_old_item(self):
        self.add_to_cart()
        cart = Cart(self.client.get("/").wsgi_request)
        old_key = list(cart.cart.keys())[0]
        self.client.post(
            reverse("orders:cart_add", args=[self.product.pk]),
            {"option_%s" % self.group.pk: str(self.value.pk), "quantity": "3", "edit_key": old_key},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        cart = Cart(self.client.get("/").wsgi_request)
        self.assertEqual(len(cart.cart), 1)
        self.assertEqual(cart.count, 3)

    def test_coupon_discount(self):
        Coupon.objects.create(code="DOCE10", type="percent", value=Decimal("10"))
        self.add_to_cart()
        response = self.client.post(
            reverse("orders:cart_apply_coupon"), {"code": "doce10"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)
        cart = Cart(self.client.get("/").wsgi_request)
        self.assertEqual(cart.discount, Decimal("11.50"))
        self.assertEqual(cart.total, Decimal("103.50"))

    def test_invalid_coupon(self):
        ok, _ = Cart(self.client.get("/").wsgi_request).apply_coupon("NAOEXISTE")
        self.assertFalse(ok)

    def test_delivery_fee_and_free_above(self):
        config = ShippingConfig.get_solo()
        config.delivery_fee = Decimal("12.00")
        config.free_delivery_above = Decimal("200.00")
        config.save()
        self.add_to_cart(quantity=1)
        self.client.post(reverse("orders:cart_set_delivery"), {"delivery_mode": "delivery"})
        cart = Cart(self.client.get("/").wsgi_request)
        self.assertEqual(cart.delivery_fee, Decimal("12.00"))
        self.assertEqual(cart.total, Decimal("127.00"))

    def test_cannot_add_unavailable_product(self):
        self.product.is_available = False
        self.product.save(update_fields=["is_available"])
        response = self.add_to_cart()
        self.assertEqual(response.status_code, 404)


class CheckoutTests(CheckoutBase):
    def test_checkout_creates_order_with_snapshot(self):
        self.add_to_cart(quantity=2)
        response = self.client.post(reverse("orders:checkout"), self.checkout_data())
        order = Order.objects.get()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(order.subtotal, Decimal("230.00"))
        self.assertEqual(order.total, Decimal("230.00"))
        self.assertEqual(order.items.count(), 1)
        self.assertEqual(order.items.first().unit_price, Decimal("115.00"))
        self.assertEqual(order.items.first().options[0]["name"], "Brigadeiro")
        self.assertEqual(order.status, Order.STATUS_AWAITING_PAYMENT)
        self.assertEqual(Cart(self.client.get("/").wsgi_request).count, 0)

    def test_quote_order_status(self):
        self.add_to_cart(extra={"requires_quote": "1"})
        self.client.post(reverse("orders:checkout"), self.checkout_data())
        order = Order.objects.get()
        self.assertEqual(order.status, Order.STATUS_AWAITING_QUOTE)
        self.assertEqual(order.payment_method, Order.PAYMENT_QUOTE)

    def test_lgpd_is_required(self):
        self.add_to_cart()
        data = self.checkout_data()
        data.pop("accept_lgpd")
        response = self.client.post(reverse("orders:checkout"), data)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Order.objects.exists())

    def test_delivery_requires_address(self):
        self.add_to_cart()
        data = self.checkout_data(delivery_mode="delivery")
        response = self.client.post(reverse("orders:checkout"), data)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Order.objects.exists())

    def test_coupon_increments_once(self):
        coupon = Coupon.objects.create(code="DOCE10", type="fixed", value=Decimal("20.00"))
        self.add_to_cart()
        self.client.post(reverse("orders:cart_apply_coupon"), {"code": "DOCE10"})
        self.client.post(reverse("orders:checkout"), self.checkout_data())
        coupon.refresh_from_db()
        self.assertEqual(coupon.used_count, 1)
        self.assertEqual(Order.objects.get().total, Decimal("95.00"))

    def test_order_access_requires_session_token(self):
        self.add_to_cart()
        self.client.post(reverse("orders:checkout"), self.checkout_data())
        order = Order.objects.get()
        url = reverse("orders:order_confirmation", args=[order.token])
        self.assertEqual(self.client.get(url).status_code, 200)

        self.assertEqual(Client().get(url).status_code, 302)

    def test_checkout_with_empty_cart_redirects(self):
        response = self.client.get(reverse("orders:checkout"))
        self.assertEqual(response.status_code, 302)

    def test_customer_is_created_and_linked(self):
        self.add_to_cart()
        self.client.post(reverse("orders:checkout"), self.checkout_data())
        order = Order.objects.get()
        self.assertIsNotNone(order.customer)
        self.assertEqual(order.customer.email, "maria@example.com")
        self.assertEqual(order.customer.orders.count(), 1)


class CouponEligibilityTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Elegível", slug="elegivel")
        self.other_category = Category.objects.create(name="Outra", slug="outra")
        self.eligible = Product.objects.create(
            name="Bolo elegível", slug="bolo-elegivel", price=Decimal("100.00"),
            category=self.category, is_available=True,
        )
        self.other = Product.objects.create(
            name="Bolo outro", slug="bolo-outro", price=Decimal("80.00"),
            category=self.other_category, is_available=True,
        )
        self.coupon = Coupon.objects.create(code="ELEG10", type="percent", value=Decimal("10"))

    def test_restricted_to_specific_product(self):
        self.coupon.eligible_products.add(self.eligible)
        items = [
            {"product_id": self.eligible.pk, "line_total": Decimal("100.00")},
            {"product_id": self.other.pk, "line_total": Decimal("80.00")},
        ]
        discount, error = self.coupon.discount_for(Decimal("180.00"), items)
        self.assertIsNone(error)
        self.assertEqual(discount, Decimal("10.00"))  # 10% de 100, não de 180

    def test_restricted_to_category(self):
        self.coupon.eligible_categories.add(self.category)
        items = [
            {"product_id": self.eligible.pk, "line_total": Decimal("100.00")},
            {"product_id": self.other.pk, "line_total": Decimal("80.00")},
        ]
        discount, error = self.coupon.discount_for(Decimal("180.00"), items)
        self.assertEqual(discount, Decimal("10.00"))

    def test_no_eligible_item_returns_error(self):
        self.coupon.eligible_products.add(self.eligible)
        items = [{"product_id": self.other.pk, "line_total": Decimal("80.00")}]
        discount, error = self.coupon.discount_for(Decimal("80.00"), items)
        self.assertIn("Nenhum produto elegível", str(error))
        self.assertEqual(discount, Decimal("0.00"))

    def test_unrestricted_coupon_keeps_previous_behaviour(self):
        items = [{"product_id": self.other.pk, "line_total": Decimal("80.00")}]
        discount, error = self.coupon.discount_for(Decimal("80.00"), items)
        self.assertIsNone(error)
        self.assertEqual(discount, Decimal("8.00"))

    def test_expired_coupon_is_rejected(self):
        self.coupon.valid_until = date.today() - timedelta(days=1)
        self.coupon.save(update_fields=["valid_until"])
        discount, error = self.coupon.discount_for(Decimal("80.00"))
        self.assertEqual(discount, Decimal("0.00"))
        self.assertIn("expirou", str(error))

    def test_usage_limit_is_enforced(self):
        self.coupon.max_uses = 1
        self.coupon.used_count = 1
        self.coupon.save(update_fields=["max_uses", "used_count"])
        discount, error = self.coupon.discount_for(Decimal("80.00"))
        self.assertEqual(discount, Decimal("0.00"))
        self.assertIn("limite de usos", str(error))


class UnifiedTransitionTests(TestCase):
    def setUp(self):
        self.ingredient = Ingredient.objects.create(
            name="Açúcar transição", slug="acucar-transicao", quantity=Decimal("1000.000"),
            unit_cost=Decimal("2.00"),
        )
        self.product = Product.objects.create(
            name="Bolo transição", slug="bolo-transicao", price=Decimal("80.00"),
            is_available=True,
        )
        recipe = Recipe.objects.create(product=self.product, yield_quantity=1)
        RecipeIngredient.objects.create(
            recipe=recipe, ingredient=self.ingredient, quantity=Decimal("100.000")
        )
        self.order = Order.objects.create(
            number="FM-TRANSICAO-1", customer_name="Ana", email="ana@example.com",
            phone="11999999999", status=Order.STATUS_AWAITING_PAYMENT,
            subtotal=Decimal("80.00"), total=Decimal("80.00"),
        )
        OrderItem.objects.create(
            order=self.order, product=self.product, product_name=self.product.name,
            quantity=1, unit_price=Decimal("80.00"), line_total=Decimal("80.00"),
        )

    def test_confirmation_reserves_and_creates_receivable(self):
        from apps.finance.models import AccountReceivable

        transition_order(self.order, Order.STATUS_CONFIRMED)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.STATUS_CONFIRMED)
        self.assertTrue(StockReservation.objects.filter(order=self.order).exists())
        self.assertTrue(AccountReceivable.objects.filter(order=self.order).exists())
        self.ingredient.refresh_from_db()
        self.assertEqual(self.ingredient.quantity, Decimal("1000.000"))

    def test_status_change_notifies_customer(self):
        from django.core import mail

        mail.outbox = []
        transition_order(self.order, Order.STATUS_CONFIRMED)
        self.assertTrue(mail.outbox)
        self.assertIn(self.order.number, mail.outbox[0].subject)

    def test_cancel_after_confirmation_releases_reservation(self):
        transition_order(self.order, Order.STATUS_CONFIRMED)
        transition_order(self.order, Order.STATUS_CANCELED)
        self.ingredient.refresh_from_db()
        self.assertEqual(self.ingredient.available_quantity, Decimal("1000.000"))


class PublicTrackingTests(TestCase):
    def setUp(self):
        self.order = Order.objects.create(
            number="FM-RASTREIO-1", customer_name="Ana", email="ana@example.com",
            phone="11999999999", total=Decimal("100.00"), subtotal=Decimal("100.00"),
        )

    def test_link_works_without_session(self):
        url = reverse("orders:order_tracking", args=[self.order.token])
        response = Client().get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.order.number)
        self.assertNotContains(response, "ana@example.com")
        self.assertNotContains(response, "11999999999")

    @override_settings(ORDER_TRACKING_TTL_DAYS=0)
    def test_expired_link_is_rejected(self):
        response = Client().get(reverse("orders:order_tracking", args=[self.order.token]))
        self.assertEqual(response.status_code, 302)


class CheckoutErrorMessageTests(TestCase):
    def test_stock_error_is_visible_on_cart_page(self):
        from apps.inventory.models import Ingredient, Recipe, RecipeIngredient

        ingredient = Ingredient.objects.create(
            name="Ingrediente escasso", slug="ingrediente-escasso", quantity=Decimal("0.000")
        )
        product = Product.objects.create(
            name="Bolo escasso", slug="bolo-escasso", price=Decimal("50.00"), is_available=True
        )
        recipe = Recipe.objects.create(product=product, yield_quantity=1)
        RecipeIngredient.objects.create(
            recipe=recipe, ingredient=ingredient, quantity=Decimal("100.000")
        )
        self.client.post(reverse("orders:cart_add", args=[product.pk]), {"quantity": "1"})
        response = self.client.post(reverse("orders:checkout"), {
            "customer_name": "Ana", "email": "ana@example.com", "phone": "11999999999",
            "delivery_mode": "pickup", "payment_method": "pix", "accept_lgpd": "on",
        })
        self.assertEqual(response.status_code, 302)
        cart_page = self.client.get(reverse("orders:cart_detail"))
        self.assertContains(cart_page, "Estoque insuficiente")


class CouponAjaxResponseTests(TestCase):
    def test_invalid_coupon_returns_ok_false(self):
        response = self.client.post(
            reverse("orders:cart_apply_coupon"), {"code": "NAOEXISTE"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["ok"])
        self.assertIn("Cupom não encontrado", response.json()["message"])


class ApiTests(CheckoutBase):
    def test_public_cart_api(self):
        self.assertEqual(self.client.get("/api/v1/carrinho/").status_code, 200)
        response = self.client.post("/api/v1/carrinho/adicionar/", {
            "product_id": self.product.pk,
            "options": {f"option_{self.group.pk}": [str(self.value.pk)]},
            "quantity": 2,
        }, content_type="application/json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["count"], 2)

        response = self.client.post("/api/v1/carrinho/cupom/", {"code": "API10"},
                                    content_type="application/json")
        self.assertEqual(response.status_code, 400)

        Coupon.objects.create(code="API10", type="fixed", value=Decimal("10.00"))
        response = self.client.post("/api/v1/carrinho/cupom/", {"code": "API10"},
                                    content_type="application/json")
        self.assertEqual(response.status_code, 200)

        response = self.client.post("/api/v1/carrinho/entrega/", {"delivery_mode": "pickup"},
                                    content_type="application/json")
        self.assertEqual(response.status_code, 200)

    def test_checkout_api_creates_order(self):
        response = self.client.post("/api/v1/checkout/", self.checkout_data(),
                                    content_type="application/json")
        self.assertEqual(response.status_code, 400)  # carrinho vazio
        self.add_to_cart()
        response = self.client.post("/api/v1/checkout/", self.checkout_data(),
                                    content_type="application/json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Order.objects.count(), 1)
        self.assertIn("number", response.json())

    def test_order_api_requires_staff(self):
        self.assertIn(self.client.get("/api/v1/pedidos/").status_code, (401, 403))
        user = User.objects.create_user(email="user@example.com", password="senha-segura-123", name="User")
        self.client.force_login(user)
        self.assertEqual(self.client.get("/api/v1/pedidos/").status_code, 403)

        staff = User.objects.create_superuser(email="staff@example.com", password="senha-segura-123", name="Staff")
        self.client.force_login(staff)
        self.assertEqual(self.client.get("/api/v1/pedidos/").status_code, 200)

    def test_token_authentication(self):
        from rest_framework.authtoken.models import Token

        user = User.objects.create_user(email="token@example.com", password="senha-segura-123", name="Token")
        token = Token.objects.create(user=user)
        self.assertEqual(self.client.get("/api/v1/auth/me/").status_code, 401)
        response = self.client.get("/api/v1/auth/me/", HTTP_AUTHORIZATION=f"Token {token.key}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["email"], "token@example.com")

    def test_audit_api_requires_staff(self):
        self.assertIn(self.client.get("/api/v1/auditoria/").status_code, (401, 403))


class ShippingFeeTests(TestCase):
    def test_zip_rule_overrides_base_fee(self):
        from apps.core.models import AppSetting

        from .shipping import fee_for_cep

        config = ShippingConfig.get_solo()
        config.delivery_enabled = True
        config.delivery_fee = Decimal("10.00")
        config.free_delivery_above = Decimal("500.00")
        config.save(update_fields=["delivery_enabled", "delivery_fee", "free_delivery_above"])
        AppSetting.objects.update_or_create(
            key="delivery_zip_rules",
            defaults={"value": '[{"prefix":"013","fee":"18.50"}]', "is_active": True},
        )
        self.assertEqual(fee_for_cep("01310-100", Decimal("100.00")), Decimal("18.50"))
        self.assertEqual(fee_for_cep("20000-000", Decimal("100.00")), Decimal("10.00"))
        self.assertEqual(fee_for_cep("01310-100", Decimal("600.00")), Decimal("0.00"))


class OrderEmailTests(TestCase):
    def test_confirmation_email_is_sent(self):
        from django.core import mail

        from .notifications import send_order_confirmation

        order = Order.objects.create(
            number="FM-EMAIL-1", customer_name="Ana", email="ana@example.com",
            phone="11999999999", status=Order.STATUS_RECEIVED,
            total=Decimal("100.00"), subtotal=Decimal("100.00"),
        )
        self.assertTrue(send_order_confirmation(order))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(order.number, mail.outbox[0].body)
