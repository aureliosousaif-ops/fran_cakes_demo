"""Testes do painel administrativo."""

import json
from datetime import date, timedelta
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from apps.catalog.models import Category, Product
from apps.marketing.models import GalleryCategory, GalleryImage
from apps.core.models import AuditLog, User
from apps.finance.models import (
    AccountPayable,
    AccountReceivable,
    Expense,
    OtherIncome,
    RecurringExpense,
)
from apps.inventory.models import (
    Ingredient,
    Recipe,
    RecipeIngredient,
    StockMovement,
    StockReservation,
)
from apps.production.models import ProductionTask
from apps.customers.models import Customer
from apps.orders.models import Order, OrderItem

from .generic import redirect_after_save


class PainelBase(TestCase):
    def setUp(self):
        self.staff = User.objects.create_superuser(
            email="painel@example.com", password="senha-segura-123", name="Painel"
        )
        self.client.force_login(self.staff)


class AccessTests(TestCase):
    def test_anonymous_is_redirected_to_login(self):
        response = self.client.get(reverse("admin_panel:dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("painel/login", response.url)

    def test_non_staff_is_denied(self):
        user = User.objects.create_user(email="cliente@example.com", password="senha-segura-123", name="Cliente")
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("admin_panel:dashboard")).status_code, 403)

    def test_login_page(self):
        self.assertEqual(self.client.get(reverse("admin_panel:login")).status_code, 200)


class PanelLoginRateLimitTests(TestCase):
    @override_settings(LOGIN_MAX_ATTEMPTS=3, LOGIN_LOCKOUT_SECONDS=60,
                       TRUST_X_FORWARDED_FOR=False, TRUSTED_PROXY_IPS=[])
    def test_repeated_failures_are_blocked(self):
        from django.core.cache import cache

        cache.clear()
        for _ in range(3):
            self.client.post("/painel/login/", {"username": "alvo@example.com", "password": "errada"})
        response = self.client.post(
            "/painel/login/", {"username": "alvo@example.com", "password": "errada"}
        )
        self.assertContains(response, "Muitas tentativas")
        cache.clear()

    @override_settings(LOGIN_MAX_ATTEMPTS=1, LOGIN_LOCKOUT_SECONDS=60,
                       TRUST_X_FORWARDED_FOR=False, TRUSTED_PROXY_IPS=[])
    def test_spoofed_forwarded_for_does_not_reset_limit(self):
        from django.core.cache import cache

        cache.clear()
        self.client.post("/painel/login/", {"username": "alvo@example.com", "password": "errada"})
        response = self.client.post(
            "/painel/login/", {"username": "alvo@example.com", "password": "errada"},
            HTTP_X_FORWARDED_FOR="10.0.0.99",
        )
        self.assertContains(response, "Muitas tentativas")
        cache.clear()

    def test_valid_staff_login_and_open_redirect_protection(self):
        User.objects.create_superuser(
            email="root@example.com", password="senha-segura-123", name="Root"
        )
        response = self.client.post(
            "/painel/login/?next=https://evil.com",
            {"username": "root@example.com", "password": "senha-segura-123"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("admin_panel:dashboard"))


class GenericRedirectTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.spec = {"urls": {"list": "admin_panel:dashboard"}}

    def _redirect(self, next_url):
        request = self.factory.post("/painel/ingrediente/novo/", {"next": next_url})
        return redirect_after_save(request, self.spec)["Location"]

    def test_local_next_is_preserved(self):
        self.assertEqual(self._redirect("/painel/estoque/"), "/painel/estoque/")

    def test_protocol_relative_next_is_rejected(self):
        self.assertEqual(self._redirect("//evil.com"), reverse("admin_panel:dashboard"))

    def test_absolute_external_next_is_rejected(self):
        self.assertEqual(self._redirect("https://evil.com"), reverse("admin_panel:dashboard"))


class StockMovementPanelTests(PainelBase):
    def setUp(self):
        super().setUp()
        self.ingredient = Ingredient.objects.create(
            name="Farinha painel", slug="farinha-painel", quantity=Decimal("10.000"),
            unit_cost=Decimal("4.00"), supplier="Fornecedor A",
        )

    def test_entry_creates_movement_and_expense(self):
        response = self.client.post(reverse("admin_panel:stock_movement_create"), {
            "ingredient": str(self.ingredient.pk),
            "movement_type": StockMovement.TYPE_IN,
            "quantity": "5.000",
            "unit_cost": "4.50",
            "date": date.today().isoformat(),
            "reason": "Compra semanal",
            "generate_expense": "on",
        })
        self.assertEqual(response.status_code, 302)
        movement = StockMovement.objects.get(ingredient=self.ingredient, reason="Compra semanal")
        self.assertEqual(movement.quantity, Decimal("5.000"))
        self.assertEqual(movement.unit_cost, Decimal("4.50"))
        expense = Expense.objects.get(reference=f"stock-movement:{movement.pk}")
        self.assertEqual(expense.amount, Decimal("22.50"))
        self.ingredient.refresh_from_db()
        self.assertEqual(self.ingredient.quantity, Decimal("15.000"))

    def test_history_shows_unit_cost(self):
        from apps.inventory.services import adjust_stock

        adjust_stock(
            self.ingredient.pk, Decimal("2.000"), StockMovement.TYPE_IN,
            unit_cost=Decimal("4.50"), reason="Custo visível",
        )
        response = self.client.get(reverse("admin_panel:stock_movements"))
        self.assertContains(response, "Custo unit.")
        self.assertContains(response, "R$ 4,50")

    def test_output_cannot_make_stock_negative(self):
        response = self.client.post(reverse("admin_panel:stock_movement_create"), {
            "ingredient": str(self.ingredient.pk),
            "movement_type": StockMovement.TYPE_OUT,
            "quantity": "99.000",
            "reason": "Teste",
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(StockMovement.objects.filter(ingredient=self.ingredient).exists())


class RecipePanelTests(PainelBase):
    def test_recipe_form_saves_ingredients(self):
        product = Product.objects.create(
            name="Produto ficha", slug="produto-ficha", price=Decimal("50.00")
        )
        ingredient = Ingredient.objects.create(
            name="Farinha ficha", slug="farinha-ficha", unit_cost=Decimal("3.00")
        )
        response = self.client.post(reverse("admin_panel:recipe_form"), {
            "product": str(product.pk),
            "name": "Receita ficha",
            "yield_quantity": "10",
            "labor_cost": "2.00",
            "packaging_cost": "1.00",
            "is_active": "on",
            "items-TOTAL_FORMS": "1",
            "items-INITIAL_FORMS": "0",
            "items-MIN_NUM_FORMS": "0",
            "items-MAX_NUM_FORMS": "1000",
            "items-0-ingredient": str(ingredient.pk),
            "items-0-quantity": "5.000",
        })
        self.assertEqual(response.status_code, 302)
        recipe = Recipe.objects.get(name="Receita ficha")
        self.assertEqual(recipe.items.count(), 1)
        self.assertEqual(recipe.total_cost, Decimal("18.00"))
        self.assertEqual(recipe.cost_per_unit, Decimal("1.80"))


class InventoryPanelTests(PainelBase):
    def test_inventory_and_production_pages_render(self):
        for name in ["inventory_list", "stock_movements", "production_agenda"]:
            with self.subTest(name=name):
                self.assertEqual(
                    self.client.get(reverse(f"admin_panel:{name}")).status_code, 200
                )


class DashboardTests(PainelBase):
    def test_metrics_come_from_database(self):
        Order.objects.create(
            number="FM-TESTE-1", customer_name="Ana", email="ana@example.com", phone="11999999999",
            status=Order.STATUS_CONFIRMED, total=Decimal("100.00"), subtotal=Decimal("100.00"),
        )
        Order.objects.create(
            number="FM-TESTE-2", customer_name="Bia", email="bia@example.com", phone="11999999998",
            status=Order.STATUS_CANCELED, total=Decimal("500.00"), subtotal=Decimal("500.00"),
        )
        response = self.client.get(reverse("admin_panel:dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["metrics"]["revenue"], Decimal("100.00"))
        self.assertEqual(response.context["metrics"]["total_orders"], 1)
        self.assertContains(response, "Faturamento confirmado")
        self.assertContains(response, "Resultado bruto estimado")
        self.assertContains(response, "Faturamento não é lucro")

    def test_period_filter(self):
        response = self.client.get(reverse("admin_panel:dashboard"), {"periodo": "7"})
        self.assertEqual(response.context["metrics"]["label"], "Últimos 7 dias")


class CrudTests(PainelBase):
    def test_product_crud(self):
        images = {
            "images-TOTAL_FORMS": "0",
            "images-INITIAL_FORMS": "0",
            "images-MIN_NUM_FORMS": "0",
            "images-MAX_NUM_FORMS": "1000",
        }
        response = self.client.post(reverse("admin_panel:product_create"), {
            "name": "Bolo novo", "slug": "bolo-novo", "price": "90.00",
            "lead_time_days": "2", "is_available": "on", **images,
        })
        self.assertEqual(response.status_code, 302)
        product = Product.objects.get(slug="bolo-novo")

        response = self.client.post(
            reverse("admin_panel:product_update", args=[product.pk]),
            {"name": "Bolo editado", "slug": "bolo-novo", "price": "95.00", "lead_time_days": "2", **images},
        )
        self.assertEqual(response.status_code, 302)
        product.refresh_from_db()
        self.assertEqual(product.name, "Bolo editado")

        self.assertEqual(
            self.client.post(reverse("admin_panel:product_delete", args=[product.pk])).status_code,
            302,
        )
        self.assertFalse(Product.objects.filter(pk=product.pk).exists())

    def test_category_crud(self):
        self.assertEqual(
            self.client.post(reverse("admin_panel:category_create"), {
                "name": "Nova categoria", "slug": "nova-categoria", "position": "1",
            }).status_code,
            302,
        )
        category = Category.objects.get(slug="nova-categoria")
        self.assertEqual(
            self.client.post(reverse("admin_panel:category_delete", args=[category.pk])).status_code,
            302,
        )

    def test_customer_crud(self):
        self.assertEqual(
            self.client.post(reverse("admin_panel:customer_create"), {
                "name": "Cliente Novo", "email": "novo@example.com", "phone": "11999999999",
            }).status_code,
            302,
        )
        customer = Customer.objects.get(email="novo@example.com")
        self.assertEqual(customer.total_orders, 0)
        self.assertEqual(
            self.client.post(reverse("admin_panel:customer_delete", args=[customer.pk])).status_code,
            302,
        )


class OrderManagementTests(PainelBase):
    def setUp(self):
        super().setUp()
        self.order = Order.objects.create(
            number="FM-PAINEL-1", customer_name="Ana", email="ana@example.com", phone="11999999999",
            status=Order.STATUS_RECEIVED, total=Decimal("100.00"), subtotal=Decimal("100.00"),
            desired_date=date.today() + timedelta(days=2),
        )

    def test_order_list_and_detail(self):
        self.assertEqual(self.client.get(reverse("admin_panel:order_list")).status_code, 200)
        self.assertEqual(
            self.client.get(reverse("admin_panel:order_detail", args=[self.order.pk])).status_code,
            200,
        )
        response = self.client.get(reverse("admin_panel:order_list"), {"status": "received"})
        self.assertContains(response, self.order.number)
        response = self.client.get(reverse("admin_panel:order_list"), {"status": "completed"})
        self.assertNotContains(response, self.order.number)

    def test_valid_status_transition_is_audited(self):
        response = self.client.post(
            reverse("admin_panel:order_status_update", args=[self.order.pk]),
            {"status": Order.STATUS_CONFIRMED, "note": "Pagamento confirmado"},
        )
        self.assertEqual(response.status_code, 302)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.STATUS_CONFIRMED)
        log = AuditLog.objects.filter(model_label="orders.Order").first()
        self.assertIsNotNone(log)
        self.assertEqual(log.changes["status"], ["received", "confirmed"])

    def test_invalid_status_transition_is_rejected(self):
        self.client.post(
            reverse("admin_panel:order_status_update", args=[self.order.pk]),
            {"status": Order.STATUS_COMPLETED},
        )
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.STATUS_RECEIVED)


class FinancePanelTests(PainelBase):
    def test_finance_pages_render(self):
        for name in ["finance_dashboard", "finance_expenses", "finance_incomes", "finance_accounts"]:
            with self.subTest(name=name):
                self.assertEqual(
                    self.client.get(reverse(f"admin_panel:{name}")).status_code, 200
                )

    def test_expense_crud(self):
        response = self.client.post(reverse("admin_panel:finance_expense_create"), {
            "description": "Energia", "amount": "120.00", "date": date.today().isoformat(),
            "is_paid": "on", "paid_at": date.today().isoformat(),
        })
        self.assertEqual(response.status_code, 302)
        expense = Expense.objects.get(description="Energia")
        self.assertEqual(
            self.client.post(reverse("admin_panel:finance_expense_delete", args=[expense.pk])).status_code,
            302,
        )
        self.assertFalse(Expense.objects.filter(pk=expense.pk).exists())

    def test_income_crud(self):
        response = self.client.post(reverse("admin_panel:finance_income_create"), {
            "description": "Reembolso", "amount": "60.00", "date": date.today().isoformat(),
            "is_received": "on", "received_at": date.today().isoformat(),
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(OtherIncome.objects.filter(description="Reembolso").exists())

    def test_mark_accounts(self):
        payable = AccountPayable.objects.create(
            description="Conta teste", amount=Decimal("50.00"), due_date=date.today()
        )
        receivable = AccountReceivable.objects.create(
            description="Receber teste", amount=Decimal("70.00"), due_date=date.today()
        )
        self.assertEqual(
            self.client.post(reverse("admin_panel:finance_account_pay", args=[payable.pk])).status_code,
            302,
        )
        self.assertEqual(
            self.client.post(reverse("admin_panel:finance_account_receive", args=[receivable.pk])).status_code,
            302,
        )
        payable.refresh_from_db()
        receivable.refresh_from_db()
        self.assertEqual(payable.status, AccountPayable.STATUS_PAID)
        self.assertEqual(receivable.status, AccountReceivable.STATUS_RECEIVED)

    def test_recurring_generation_endpoint(self):
        RecurringExpense.objects.create(
            description="Aluguel", amount=Decimal("500.00"),
            next_due_date=date.today() - timedelta(days=1),
        )
        self.assertEqual(
            self.client.post(reverse("admin_panel:finance_recurring_generate")).status_code, 302
        )
        self.assertEqual(Expense.objects.count(), 1)

    def test_mark_order_paid(self):
        order = Order.objects.create(
            number="FM-PAGO-1", customer_name="Ana", email="ana@example.com", phone="11999999999",
            status=Order.STATUS_CONFIRMED, total=Decimal("100.00"), subtotal=Decimal("100.00"),
        )
        self.assertEqual(
            self.client.post(reverse("admin_panel:order_mark_paid", args=[order.pk])).status_code,
            302,
        )
        order.refresh_from_db()
        self.assertIsNotNone(order.paid_at)

    def test_payment_history_page(self):
        response = self.client.get(reverse("admin_panel:payment_history"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Mercado Pago")

    def test_exports(self):
        csv_response = self.client.get(reverse("admin_panel:finance_export_csv"))
        self.assertEqual(csv_response.status_code, 200)
        self.assertIn(b"Data", csv_response.content)

        pdf_response = self.client.get(reverse("admin_panel:finance_export_pdf"))
        self.assertEqual(pdf_response.status_code, 200)
        self.assertTrue(pdf_response.content.startswith(b"%PDF"))


class StockIntegrationTests(PainelBase):
    def setUp(self):
        super().setUp()
        self.ingredient = Ingredient.objects.create(
            name="Açúcar integration", slug="acucar-integration",
            quantity=Decimal("1000.000"), unit_cost=Decimal("1.00"),
        )
        self.product = Product.objects.create(
            name="Bolo integration", slug="bolo-integration", price=Decimal("50.00")
        )
        recipe = Recipe.objects.create(product=self.product, yield_quantity=1)
        RecipeIngredient.objects.create(recipe=recipe, ingredient=self.ingredient, quantity=Decimal("100.000"))
        self.order = Order.objects.create(
            number="FM-INTEGRATION-1", customer_name="Ana", email="ana@example.com",
            phone="11999999999", total=Decimal("50.00"), subtotal=Decimal("50.00"),
        )
        OrderItem.objects.create(
            order=self.order, product=self.product, product_name=self.product.name,
            quantity=1, unit_price=Decimal("50.00"), line_total=Decimal("50.00"),
        )

    def _set_status(self, status):
        return self.client.post(
            reverse("admin_panel:order_status_update", args=[self.order.pk]),
            {"status": status},
        )

    def test_confirm_reserves_and_schedules(self):
        self.assertEqual(self._set_status(Order.STATUS_CONFIRMED).status_code, 302)
        self.assertEqual(StockReservation.objects.filter(order=self.order).count(), 1)
        self.assertEqual(ProductionTask.objects.filter(order=self.order).count(), 1)
        self.ingredient.refresh_from_db()
        self.assertEqual(self.ingredient.quantity, Decimal("1000.000"))
        self.assertEqual(self.ingredient.reserved_quantity, Decimal("100.000"))

    def test_in_production_consumes(self):
        self._set_status(Order.STATUS_CONFIRMED)
        self.assertEqual(self._set_status(Order.STATUS_IN_PRODUCTION).status_code, 302)
        self.ingredient.refresh_from_db()
        self.assertEqual(self.ingredient.quantity, Decimal("900.000"))
        self.assertEqual(self.ingredient.reserved_quantity, Decimal("0.000"))

    def test_cancel_reverses_consumption(self):
        self._set_status(Order.STATUS_CONFIRMED)
        self._set_status(Order.STATUS_IN_PRODUCTION)
        self.assertEqual(self._set_status(Order.STATUS_CANCELED).status_code, 302)
        self.ingredient.refresh_from_db()
        self.assertEqual(self.ingredient.quantity, Decimal("1000.000"))


class GalleryManagementTests(PainelBase):
    GIF = bytes.fromhex(
        "47494638396101000100800000000000ffffff21f90401000000002c00000000010001000002024401003b"
    )

    def test_gallery_crud_and_categories(self):
        response = self.client.post(reverse("admin_panel:gallery_category_create"), {
            "name": "Bolos especiais", "slug": "bolos-especiais", "position": "1", "is_active": "on",
        })
        self.assertEqual(response.status_code, 302)
        category = GalleryCategory.objects.get(slug="bolos-especiais")

        response = self.client.post(reverse("admin_panel:gallery_create"), {
            "title": "Bolo de teste",
            "alt": "Bolo de teste",
            "category": str(category.pk),
            "position": "0",
            "is_active": "on",
            "image": SimpleUploadedFile("bolo.gif", self.GIF, content_type="image/gif"),
        })
        self.assertEqual(response.status_code, 302)
        image = GalleryImage.objects.get(title="Bolo de teste")
        self.assertEqual(image.category, category)

        self.assertEqual(
            self.client.post(reverse("admin_panel:gallery_delete", args=[image.pk])).status_code, 302
        )
        self.assertFalse(GalleryImage.objects.filter(pk=image.pk).exists())

    def test_gallery_filter_and_reorder(self):
        category = GalleryCategory.objects.create(name="Doces", slug="doces")
        first = GalleryImage.objects.create(
            title="Primeira", image="galeria/primeira.webp", category=category, position=0
        )
        second = GalleryImage.objects.create(
            title="Segunda", image="galeria/segunda.webp", category=category, position=1
        )
        response = self.client.get(reverse("admin_panel:gallery_list"), {"categoria": "doces"})
        self.assertContains(response, "Primeira")
        self.assertContains(response, "Segunda")

        response = self.client.post(
            reverse("admin_panel:image_reorder"),
            data=json.dumps({"ids": [second.pk, first.pk]}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 302)
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(second.position, 0)
        self.assertEqual(first.position, 1)

    def test_product_form_accepts_gallery_images(self):
        images = {
            "images-TOTAL_FORMS": "1", "images-INITIAL_FORMS": "0",
            "images-MIN_NUM_FORMS": "0", "images-MAX_NUM_FORMS": "1000",
            "images-0-position": "0", "images-0-alt": "Detalhe do bolo",
        }
        response = self.client.post(reverse("admin_panel:product_create"), {
            "name": "Bolo com fotos", "slug": "bolo-com-fotos", "price": "120.00",
            "lead_time_days": "2", **images,
            "images-0-image": SimpleUploadedFile("detalhe.gif", self.GIF, content_type="image/gif"),
        })
        self.assertEqual(response.status_code, 302)
        product = Product.objects.get(slug="bolo-com-fotos")
        self.assertEqual(product.images.count(), 1)


class UnifiedPanelTests(PainelBase):
    def test_ingredient_crud_in_panel(self):
        response = self.client.post(reverse("admin_panel:ingredient_create"), {
            "name": "Farinha de trigo", "slug": "farinha-de-trigo", "category": "flour",
            "unit": "kg", "quantity": "10.000", "min_quantity": "2.000",
            "unit_cost": "4.50", "supplier": "Fornecedor A", "is_active": "on",
        })
        self.assertEqual(response.status_code, 302)
        ingredient = Ingredient.objects.get(slug="farinha-de-trigo")
        self.assertContains(self.client.get(reverse("admin_panel:ingredient_list")), "Farinha de trigo")
        self.assertEqual(
            self.client.post(reverse("admin_panel:ingredient_delete", args=[ingredient.pk])).status_code,
            302,
        )
        self.assertFalse(Ingredient.objects.filter(pk=ingredient.pk).exists())

    def test_coupon_crud_in_panel(self):
        from apps.orders.models import Coupon

        response = self.client.post(reverse("admin_panel:coupon_create"), {
            "code": "BEMVINDO10", "type": "percent", "value": "10.00",
            "min_purchase": "0.00", "max_uses": "5", "is_active": "on",
        })
        self.assertEqual(response.status_code, 302)
        coupon = Coupon.objects.get(code="BEMVINDO10")
        self.assertEqual(coupon.value, Decimal("10.00"))

    def test_shipping_settings_singleton(self):
        from apps.orders.models import ShippingConfig

        response = self.client.post(reverse("admin_panel:shipping_create"), {
            "pickup_enabled": "on", "delivery_enabled": "on",
            "delivery_fee": "12.00", "free_delivery_above": "150.00",
            "pickup_instructions": "Retirar no balcão", "delivery_instructions": "",
        })
        self.assertEqual(response.status_code, 302)
        config = ShippingConfig.get_solo()
        self.assertEqual(config.delivery_fee, Decimal("12.00"))
        self.assertEqual(ShippingConfig.objects.count(), 1)

    def test_website_content_crud_in_panel(self):
        from apps.website.models import Differentiator

        response = self.client.post(reverse("admin_panel:differentiator_create"), {
            "title": "Feito à mão", "description": "Cada detalhe importa",
            "icon": "heart", "position": "1", "is_active": "on",
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Differentiator.objects.filter(title="Feito à mão").exists())


class RolesAndPermissionsTests(TestCase):
    def setUp(self):
        from apps.core.roles import ensure_roles

        ensure_roles()
        self.staff = User.objects.create_user(
            email="atendente@example.com", name="Atendente", password="senha12345", is_staff=True
        )
        self.client.force_login(self.staff)

    def test_roles_created_idempotently(self):
        from django.contrib.auth.models import Group

        from apps.core.roles import ensure_roles

        ensure_roles()
        self.assertEqual(Group.objects.filter(name__in=["Proprietário", "Administrador", "Atendente", "Produção", "Financeiro"]).count(), 5)

    def test_attendant_cannot_access_finance_or_settings(self):
        from django.contrib.auth.models import Group

        self.staff.groups.add(Group.objects.get(name="Atendente"))
        self.assertEqual(self.client.get(reverse("admin_panel:finance_dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin_panel:shipping_list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin_panel:product_list")).status_code, 200)

    def test_finance_role_can_access_finance_but_not_ingredients(self):
        from django.contrib.auth.models import Group

        self.staff.groups.add(Group.objects.get(name="Financeiro"))
        self.assertEqual(self.client.get(reverse("admin_panel:finance_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin_panel:ingredient_list")).status_code, 403)

    def test_roles_page_requires_superuser(self):
        self.assertEqual(self.client.get(reverse("admin_panel:roles")).status_code, 403)
        superuser = User.objects.create_superuser(
            email="dono@example.com", name="Dono", password="senha12345"
        )
        self.client.force_login(superuser)
        self.assertEqual(self.client.get(reverse("admin_panel:roles")).status_code, 200)


class LoyaltyPanelTests(PainelBase):
    def test_reward_crud_in_panel(self):
        from apps.accounts.models import Reward

        response = self.client.post(reverse("admin_panel:reward_create"), {
            "name": "Café grátis", "description": "Um café na retirada",
            "points_cost": "20", "is_active": "on", "position": "1",
        })
        self.assertEqual(response.status_code, 302)
        reward = Reward.objects.get(name="Café grátis")
        self.assertContains(self.client.get(reverse("admin_panel:reward_list")), "Café grátis")
        self.assertEqual(
            self.client.post(reverse("admin_panel:reward_delete", args=[reward.pk])).status_code, 302
        )

    def test_redemption_approval(self):
        from apps.accounts.models import Redemption, Reward

        user = User.objects.create_user(email="resgate@example.com", name="Resgate", password="senha12345")
        reward = Reward.objects.create(name="Brinde", points_cost=10)
        redemption = Redemption.objects.create(user=user, reward=reward, points_cost=10)
        response = self.client.post(
            reverse("admin_panel:redemption_update", args=[redemption.pk]),
            {"status": Redemption.STATUS_APPROVED, "notes": "Aprovado"},
        )
        self.assertEqual(response.status_code, 302)
        redemption.refresh_from_db()
        self.assertEqual(redemption.status, Redemption.STATUS_APPROVED)

    def test_marketing_audience_csv_respects_consent(self):
        from apps.customers.models import Customer

        Customer.objects.create(name="Com consentimento", email="sim@example.com", accepts_marketing=True)
        Customer.objects.create(name="Sem consentimento", email="nao@example.com", accepts_marketing=False)
        response = self.client.get(reverse("admin_panel:marketing_audience_csv"))
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"sim@example.com", response.content)
        self.assertNotIn(b"nao@example.com", response.content)
