"""Testes de interface do gerenciamento de usuários do painel."""

from django.core import mail
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from apps.core.hierarchy import (
    ROLE_CLIENT,
    ROLE_DEVELOPER,
    ROLE_MANAGER,
    ROLE_OWNER,
    apply_role,
)
from apps.core.models import User
from apps.core.roles import ensure_roles
from apps.website.models import StoreProfile


class UserAdminUiTests(TestCase):
    def setUp(self):
        ensure_roles()
        self.developer = User.objects.create_superuser(
            email="ui-dev@example.com", password="senha-segura-123", name="Dev"
        )
        self.owner = User.objects.create_user(
            email="ui-owner@example.com", password="senha-segura-123",
            name="Owner", is_staff=True, role=ROLE_OWNER,
        )
        self.manager = User.objects.create_user(
            email="ui-manager@example.com", password="senha-segura-123",
            name="Manager", is_staff=True, role=ROLE_MANAGER,
        )
        self.client_user = User.objects.create_user(
            email="ui-client@example.com", password="senha-segura-123", name="Cliente"
        )
        apply_role(self.owner, ROLE_OWNER)
        apply_role(self.manager, ROLE_MANAGER)

    def test_owner_sees_user_management_but_limited_role_options(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("admin_panel:user_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.developer.email)
        self.assertContains(response, "Usuários e cargos")
        # O filtro permite consultar qualquer cargo; a concessão é que é limitada.
        create_page = self.client.get(reverse("admin_panel:user_create")).content.decode()
        self.assertNotIn('value="PROPRIETARIO"', create_page)
        self.assertIn('value="GERENTE"', create_page)
        self.assertNotIn('value="DESENVOLVEDOR"', create_page)

    def test_developer_sees_all_role_options(self):
        self.client.force_login(self.developer)
        page = self.client.get(reverse("admin_panel:user_create")).content.decode()
        for role in (ROLE_DEVELOPER, ROLE_OWNER, ROLE_MANAGER, ROLE_CLIENT):
            self.assertIn(f'value="{role}"', page)

    def test_manager_and_client_cannot_reach_user_pages(self):
        for user in (self.manager, self.client_user):
            with self.subTest(user=user.email):
                self.client.force_login(user)
                for name in ("user_list", "user_create"):
                    self.assertEqual(self.client.get(reverse(f"admin_panel:{name}")).status_code, 403)
                self.assertEqual(
                    self.client.get(reverse("admin_panel:user_role_confirm", args=[self.client_user.pk])).status_code,
                    403,
                )

    def test_navigation_hides_unavailable_modules(self):
        self.client.force_login(self.manager)
        page = self.client.get(reverse("admin_panel:dashboard")).content.decode()
        self.assertIn("Pedidos", page)
        self.assertNotIn("Financeiro</a>", page)
        self.assertNotIn("Parâmetros técnicos", page)
        self.assertNotIn("Usuários e cargos</a>", page)

        self.client.force_login(self.owner)
        page = self.client.get(reverse("admin_panel:dashboard")).content.decode()
        self.assertIn("Financeiro</a>", page)
        self.assertIn("Usuários e cargos</a>", page)
        self.assertNotIn("Parâmetros técnicos", page)
        self.assertNotIn("Admin avançado", page)

    def test_csrf_is_enforced_on_role_change(self):
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.developer)
        response = csrf_client.post(
            reverse("admin_panel:user_role_update", args=[self.client_user.pk]),
            {"role": ROLE_MANAGER, "confirmado": "on"},
        )
        self.assertEqual(response.status_code, 403)
        self.client_user.refresh_from_db()
        self.assertEqual(self.client_user.role, ROLE_CLIENT)

    def test_owner_can_edit_store_profile_and_faq(self):
        """Edição visual da loja pelo painel, sem Django Admin."""

        self.client.force_login(self.owner)
        response = self.client.post(reverse("admin_panel:store_profile_create"), {
            "store_name": "Fran Menezes Doceria", "email": "contato@example.com",
            "phone": "11999999999", "whatsapp_number": "11999999999",
            "instagram_url": "https://instagram.com/exemplo", "opening_hours": "Seg-Sex 9h-18h",
            "delivery_info": "Entrega em toda a cidade", "is_active": "on",
        })
        self.assertEqual(response.status_code, 302)
        self.client.post(reverse("admin_panel:faq_item_create"), {
            "question": "Vocês entregam?", "answer": "Sim", "position": "1", "is_active": "on",
        })
        home = self.client.get(reverse("website:home")).content.decode()
        self.assertIn("contato@example.com", home)
        self.assertIn("Vocês entregam?", home)
        self.assertIn("Entrega em toda a cidade", home)

    def test_manager_cannot_edit_store_profile(self):
        self.client.force_login(self.manager)
        self.assertEqual(
            self.client.get(reverse("admin_panel:store_profile_list")).status_code, 403
        )

    def test_filters_by_role_and_status(self):
        self.client.force_login(self.developer)
        response = self.client.get(reverse("admin_panel:user_list"), {"role": ROLE_MANAGER, "is_active": "1"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.manager.email)
        self.assertNotContains(response, self.client_user.email)

    def test_toggle_confirmation_is_csp_safe(self):
        """Handle inline é bloqueado pela CSP; usar data-confirm é obrigatório."""

        self.client.force_login(self.developer)
        page = self.client.get(reverse("admin_panel:user_list")).content.decode()
        self.assertIn("data-confirm=", page)
        self.assertNotIn("onsubmit=", page)

    def test_role_change_form_never_preselects_current_role(self):
        """O cargo atual não é destino válido e não pode virar padrão do select."""

        self.client.force_login(self.developer)
        response = self.client.get(
            reverse("admin_panel:user_role_confirm", args=[self.client_user.pk])
        )
        self.assertEqual(response.status_code, 200)
        form = response.context["form"]
        self.assertNotIn("role", form.initial)
        self.assertEqual(form.fields["role"].choices[0][0], "")
        self.assertNotIn(f'value="{ROLE_CLIENT}" selected', response.content.decode())

    def test_store_profile_and_faq_are_reachable_from_navigation(self):
        self.client.force_login(self.owner)
        page = self.client.get(reverse("admin_panel:dashboard")).content.decode()
        self.assertIn(reverse("admin_panel:store_profile_list"), page)
        self.assertIn(reverse("admin_panel:faq_item_list"), page)

    def test_banner_text_from_store_profile_is_visible_on_home(self):
        StoreProfile.objects.create(
            pk=1, store_name="Fran Menezes Doceria",
            banner_text="Encomendas abertas para a semana", is_active=True,
        )
        home = self.client.get(reverse("website:home")).content.decode()
        self.assertIn("Encomendas abertas para a semana", home)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_created_account_receives_invite_email(self):
        """Conta sem senha utilizável era ignorada por PasswordResetForm."""

        self.client.force_login(self.developer)
        response = self.client.post(reverse("admin_panel:user_create"), {
            "name": "Convidado", "email": "convidado@example.com", "role": ROLE_MANAGER,
        })
        self.assertEqual(response.status_code, 302)
        created = User.objects.get(email="convidado@example.com")
        self.assertTrue(created.has_usable_password())
        from django.contrib.messages import get_messages
        feedback = [str(m) for m in get_messages(response.wsgi_request)]
        self.assertEqual(len(mail.outbox), 1, feedback)
        self.assertIn(created.email, mail.outbox[0].to)
