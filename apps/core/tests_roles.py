"""Testes obrigatórios da hierarquia de cargos e da matriz de permissões.

Cada teste verifica a regra no backend (view ou API), não apenas a presença ou
ausência de botões no HTML. Nenhuma credencial real é utilizada.
"""

from django.test import TestCase
from django.urls import reverse

from apps.core.hierarchy import (
    ROLE_CLIENT,
    ROLE_DEVELOPER,
    ROLE_MANAGER,
    ROLE_OWNER,
    apply_role,
    can_grant,
)
from apps.core.models import AuditLog, User
from apps.core.roles import ensure_roles
from apps.customers.models import Customer
from apps.orders.models import Order


class RoleHierarchyBase(TestCase):
    """Fixture com um usuário para cada cargo e grupos sincronizados."""

    def setUp(self):
        ensure_roles()
        self.developer = User.objects.create_superuser(
            email="dev@example.com", password="senha-segura-123", name="Dev"
        )
        self.owner = User.objects.create_user(
            email="owner@example.com", password="senha-segura-123",
            name="Owner", is_staff=True, role=ROLE_OWNER,
        )
        self.manager = User.objects.create_user(
            email="manager@example.com", password="senha-segura-123",
            name="Manager", is_staff=True, role=ROLE_MANAGER,
        )
        self.client_user = User.objects.create_user(
            email="cliente@example.com", password="senha-segura-123", name="Cliente"
        )
        apply_role(self.owner, ROLE_OWNER)
        apply_role(self.manager, ROLE_MANAGER)

    def change_role(self, actor, target, role, confirm=True, extra=None):
        """POST direto na view de alteração (CSRF desativado no TestClient)."""

        self.client.force_login(actor)
        data = {"role": role}
        if confirm:
            data["confirmado"] = "on"
        data.update(extra or {})
        return self.client.post(
            reverse("admin_panel:user_role_update", args=[target.pk]), data
        )


class RoleMatrixTests(RoleHierarchyBase):
    def test_matrix_can_grant(self):
        """Matriz completa de concessão de cargos."""

        cases = [
            (ROLE_DEVELOPER, ROLE_DEVELOPER, True),
            (ROLE_DEVELOPER, ROLE_OWNER, True),
            (ROLE_DEVELOPER, ROLE_MANAGER, True),
            (ROLE_DEVELOPER, ROLE_CLIENT, True),
            (ROLE_OWNER, ROLE_DEVELOPER, False),
            (ROLE_OWNER, ROLE_OWNER, False),
            (ROLE_OWNER, ROLE_MANAGER, True),
            (ROLE_OWNER, ROLE_CLIENT, True),
            (ROLE_MANAGER, ROLE_CLIENT, False),
            (ROLE_MANAGER, ROLE_MANAGER, False),
            (ROLE_CLIENT, ROLE_CLIENT, False),
        ]
        for actor_role, target_role, expected in cases:
            with self.subTest(actor=actor_role, target=target_role):
                self.assertIs(can_grant(actor_role, target_role), expected)

    def test_01_developer_can_grant_owner(self):
        response = self.change_role(self.developer, self.client_user, ROLE_OWNER)
        self.assertEqual(response.status_code, 302)
        self.client_user.refresh_from_db()
        self.assertEqual(self.client_user.role, ROLE_OWNER)
        self.assertTrue(self.client_user.is_staff)
        self.assertFalse(self.client_user.is_superuser)
        self.assertTrue(self.client_user.groups.filter(name="Proprietário").exists())

    def test_02_owner_cannot_grant_owner(self):
        target = User.objects.create_user(email="alvo@example.com", password="senha-segura-123", name="Alvo")
        response = self.change_role(self.owner, target, ROLE_OWNER)
        self.assertEqual(response.status_code, 403)
        target.refresh_from_db()
        self.assertEqual(target.role, ROLE_CLIENT)

    def test_03_owner_can_grant_manager(self):
        target = User.objects.create_user(email="novo-gerente@example.com", password="senha-segura-123", name="Gerente")
        response = self.change_role(self.owner, target, ROLE_MANAGER)
        self.assertEqual(response.status_code, 302)
        target.refresh_from_db()
        self.assertEqual(target.role, ROLE_MANAGER)
        self.assertTrue(target.groups.filter(name="Gerente").exists())

    def test_04_owner_can_create_client(self):
        self.client.force_login(self.owner)
        response = self.client.post(reverse("admin_panel:user_create"), {
            "name": "Cliente Novo", "email": "cliente-novo@example.com", "role": ROLE_CLIENT,
        })
        self.assertEqual(response.status_code, 302)
        created = User.objects.get(email="cliente-novo@example.com")
        self.assertEqual(created.role, ROLE_CLIENT)
        self.assertFalse(created.is_staff)
        self.assertTrue(Customer.objects.filter(user=created).exists())

    def test_05_manager_cannot_promote_anyone(self):
        target = User.objects.create_user(email="promovido@example.com", password="senha-segura-123", name="Alvo")
        self.assertEqual(self.change_role(self.manager, target, ROLE_MANAGER).status_code, 403)
        target.refresh_from_db()
        self.assertEqual(target.role, ROLE_CLIENT)
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(reverse("admin_panel:user_list")).status_code, 403)

    def test_06_client_cannot_access_dashboard(self):
        self.client.force_login(self.client_user)
        self.assertEqual(self.client.get(reverse("admin_panel:dashboard")).status_code, 403)

    def test_07_client_cannot_see_other_customer_orders(self):
        other = Customer.objects.create(name="Outra", email="outra@example.com")
        order = Order.objects.create(
            number="FM-IDOR-1", customer=other, customer_name="Outra",
            email="outra@example.com", phone="11999999999",
            status=Order.STATUS_RECEIVED, total="100.00", subtotal="100.00",
        )
        self.client.force_login(self.client_user)
        response = self.client.get(reverse("accounts:order_detail", args=[order.token]))
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse("accounts:order_list"))
        self.assertNotContains(self.client.get(reverse("accounts:order_list")), order.number)

    def test_08_client_cannot_change_own_role(self):
        response = self.change_role(self.client_user, self.client_user, ROLE_DEVELOPER)
        self.assertEqual(response.status_code, 403)
        self.client_user.refresh_from_db()
        self.assertEqual(self.client_user.role, ROLE_CLIENT)

    def test_09_manager_cannot_access_technical_settings(self):
        self.client.force_login(self.manager)
        self.assertEqual(
            self.client.get(reverse("admin_panel:app_setting_list")).status_code, 403
        )
        self.assertEqual(self.client.get("/api/v1/usuarios/").status_code, 403)

    def test_10_api_direct_requests_respect_permissions(self):
        url = "/api/v1/usuarios/"
        self.assertIn(self.client.get(url).status_code, (401, 403))
        self.client.force_login(self.client_user)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertContains(self.client.get(url), self.developer.email)

        # Proprietário não pode rebaixar desenvolvedor nem se promover pela API.
        response = self.client.post(
            reverse("api:user-role", args=[self.developer.pk]),
            {"role": ROLE_CLIENT}, content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)
        self.developer.refresh_from_db()
        self.assertEqual(self.developer.role, ROLE_DEVELOPER)

    def test_11_unauthorized_users_get_403_or_redirect(self):
        response = self.client.get(reverse("admin_panel:user_list"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("painel/login", response.url)
        self.client.force_login(self.client_user)
        self.assertEqual(self.client.get(reverse("admin_panel:user_list")).status_code, 403)

    def test_12_privilege_escalation_is_blocked(self):
        # Formulário de criação rejeita cargo não permitido ao proprietário.
        self.client.force_login(self.owner)
        response = self.client.post(reverse("admin_panel:user_create"), {
            "name": "Invasor", "email": "invasor@example.com", "role": ROLE_OWNER,
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(email="invasor@example.com").exists())
        # API ignora is_superuser enviado pelo cliente: cargo é derivado no backend.
        self.client.force_login(self.developer)
        target = User.objects.create_user(email="alvo2@example.com", password="senha-segura-123", name="Alvo")
        response = self.client.post(
            reverse("api:user-role", args=[target.pk]),
            {"role": ROLE_MANAGER, "is_superuser": True}, content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        target.refresh_from_db()
        self.assertFalse(target.is_superuser)
        self.assertEqual(target.role, ROLE_MANAGER)
        self.assertTrue(AuditLog.objects.filter(
            action=AuditLog.ACTION_UPDATE, object_id=str(target.pk)
        ).exists())

    def test_13_role_change_generates_audit_log(self):
        self.change_role(self.developer, self.client_user, ROLE_MANAGER)
        log = AuditLog.objects.filter(
            model_label="core.User", action=AuditLog.ACTION_UPDATE
        ).order_by("-created_at").first()
        self.assertIsNotNone(log)
        self.assertEqual(log.changes["cargo_anterior"], "Cliente")
        self.assertEqual(log.changes["cargo_novo"], "Gerente")
        self.assertEqual(log.changes["alterado_por"], self.developer.email)
        self.assertEqual(log.user, self.developer)

    def test_14_public_registration_always_creates_client(self):
        response = self.client.post(reverse("accounts:register"), {
            "name": "Inscrito", "email": "inscrito@example.com", "phone": "11999999999",
            "password1": "senha-super-segura-123", "password2": "senha-super-segura-123",
            "accept_terms": "on",
            # Tentativa de escalada: campos não declarados devem ser ignorados.
            "role": ROLE_DEVELOPER, "is_staff": "on", "is_superuser": "on",
        })
        self.assertEqual(response.status_code, 302)
        created = User.objects.get(email="inscrito@example.com")
        self.assertEqual(created.role, ROLE_CLIENT)
        self.assertFalse(created.is_staff)
        self.assertFalse(created.is_superuser)

    def test_15_owner_cannot_change_developer_role(self):
        response = self.change_role(self.owner, self.developer, ROLE_CLIENT)
        self.assertEqual(response.status_code, 403)
        self.developer.refresh_from_db()
        self.assertEqual(self.developer.role, ROLE_DEVELOPER)
        self.assertTrue(self.developer.is_superuser)

    def test_16_developer_can_create_another_developer(self):
        self.client.force_login(self.developer)
        response = self.client.post(reverse("admin_panel:user_create"), {
            "name": "Segundo Dev", "email": "dev2@example.com", "role": ROLE_DEVELOPER,
        })
        self.assertEqual(response.status_code, 302)
        created = User.objects.get(email="dev2@example.com")
        self.assertEqual(created.role, ROLE_DEVELOPER)
        self.assertTrue(created.is_superuser)

    def test_17_role_change_requires_confirmation(self):
        target = User.objects.create_user(email="sem-confirmacao@example.com", password="senha-segura-123", name="Alvo")
        response = self.change_role(self.developer, target, ROLE_MANAGER, confirm=False)
        self.assertEqual(response.status_code, 302)  # volta com mensagem de erro
        target.refresh_from_db()
        self.assertEqual(target.role, ROLE_CLIENT)

    def test_18_session_is_invalidated_when_role_changes(self):
        target = User.objects.create_user(email="sessao@example.com", password="senha-segura-123", name="Alvo")
        other_client = self.client_class()
        other_client.force_login(target)
        self.assertEqual(other_client.get(reverse("admin_panel:dashboard")).status_code, 403)
        self.change_role(self.developer, target, ROLE_MANAGER)
        # O middleware compara o cargo da sessão com o do banco e desloga.
        response = other_client.get(reverse("accounts:dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/conta/entrar/", response.url)

    def test_19_owner_cannot_toggle_developer_account(self):
        self.client.force_login(self.owner)
        response = self.client.post(reverse("admin_panel:user_toggle_active", args=[self.developer.pk]))
        self.assertEqual(response.status_code, 302)
        self.developer.refresh_from_db()
        self.assertTrue(self.developer.is_active)

    def test_20_developer_can_toggle_manager_account(self):
        self.client.force_login(self.developer)
        self.client.post(reverse("admin_panel:user_toggle_active", args=[self.manager.pk]))
        self.manager.refresh_from_db()
        self.assertFalse(self.manager.is_active)

    def test_21_owner_cannot_access_technical_settings(self):
        """Parâmetros técnicos são privativos de DESENVOLVEDOR, não de PROPRIETÁRIO."""

        self.client.force_login(self.owner)
        self.assertEqual(
            self.client.get(reverse("admin_panel:app_setting_list")).status_code, 403
        )

    def test_22_developer_can_demote_another_developer(self):
        """Rebaixar desenvolvedor deve remover is_superuser, is_staff e grupos."""

        other = User.objects.create_superuser(
            email="dev-rebaixado@example.com", password="senha-segura-123", name="Dev 2"
        )
        response = self.change_role(self.developer, other, ROLE_CLIENT)
        self.assertEqual(response.status_code, 302)
        other.refresh_from_db()
        self.assertEqual(other.role, ROLE_CLIENT)
        self.assertFalse(other.is_superuser)
        self.assertFalse(other.is_staff)
        self.assertFalse(other.groups.exists())

    def test_23_developer_cannot_change_own_role(self):
        response = self.change_role(self.developer, self.developer, ROLE_OWNER)
        self.assertEqual(response.status_code, 403)
        self.developer.refresh_from_db()
        self.assertEqual(self.developer.role, ROLE_DEVELOPER)
        self.assertTrue(self.developer.is_superuser)

    def test_24_toggle_active_matrix(self):
        """Proprietário bloqueia gerentes/clientes, mas não outros proprietários."""

        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("admin_panel:user_toggle_active", args=[self.manager.pk])
        )
        self.assertEqual(response.status_code, 302)
        self.manager.refresh_from_db()
        self.assertFalse(self.manager.is_active)

        self.client.post(reverse("admin_panel:user_toggle_active", args=[self.client_user.pk]))
        self.client_user.refresh_from_db()
        self.assertFalse(self.client_user.is_active)

        self.client.post(reverse("admin_panel:user_toggle_active", args=[self.owner.pk]))
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.is_active)

        self.client.force_login(self.developer)
        self.client.post(reverse("admin_panel:user_toggle_active", args=[self.developer.pk]))
        self.developer.refresh_from_db()
        self.assertTrue(self.developer.is_active)

    def test_25_legacy_group_does_not_grant_api_access_to_client(self):
        from django.contrib.auth.models import Group

        self.client_user.groups.add(Group.objects.get(name="Proprietário"))
        self.client.force_login(self.client_user)
        self.assertEqual(self.client.get("/api/v1/auditoria/").status_code, 403)
        self.assertEqual(self.client.get("/api/v1/pedidos/").status_code, 403)
        self.assertEqual(self.client.get("/api/v1/financeiro/resumo/").status_code, 403)

    def test_26_legacy_role_assignment_keeps_hierarchy_in_sync(self):
        self.client.force_login(self.developer)
        response = self.client.post(reverse("admin_panel:roles"), {
            "email": self.manager.email, "role": "Proprietário",
        })
        self.assertEqual(response.status_code, 302)
        self.manager.refresh_from_db()
        self.assertEqual(self.manager.role, ROLE_OWNER)

        # Um cliente não pode ser promovido por esta tela técnica.
        self.client.post(reverse("admin_panel:roles"), {
            "email": self.client_user.email, "role": "Gerente",
        })
        self.client_user.refresh_from_db()
        self.assertEqual(self.client_user.role, ROLE_CLIENT)

    def test_27_admin_form_cannot_create_superuser_below_developer(self):
        from django.contrib.auth.hashers import make_password

        from apps.core.admin import UserAdminForm

        form = UserAdminForm(data={
            "email": "admin-nivel@example.com", "name": "Admin",
            "password": make_password("SenhaSuperSegura123!@#"),
            "date_joined": "2026-01-01T00:00:00Z",
            "role": ROLE_CLIENT, "is_staff": "on", "is_superuser": "on",
        })
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["role"], ROLE_DEVELOPER)

