"""Papéis do painel com permissões granulares por modelo.

``painel_required`` continua exigindo ``is_staff``; este módulo complementa o
acesso com permissões do Django, sem alterar o comportamento existente.

Relação com a hierarquia: os grupos abaixo respondem "o que a área permite";
``apps.core.hierarchy`` responde "quem pode conceder cada cargo". O grupo
"Proprietário" é atribuído automaticamente a ``ROLE_OWNER`` e o grupo "Gerente"
a ``ROLE_MANAGER``. DESENVOLVEDOR é superusuário (bypassa permissões) e CLIENTE
não pertence a nenhum grupo administrativo.
"""

from functools import wraps

from django.apps import apps
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import PermissionDenied

ROLE_OWNER = "Proprietário"
ROLE_ADMIN = "Administrador"
ROLE_ATTENDANT = "Atendente"
ROLE_PRODUCTION = "Produção"
ROLE_FINANCE = "Financeiro"
# Grupo operacional associado ao cargo GERENTE da hierarquia.
ROLE_MANAGER = "Gerente"

ROLE_DEFINITIONS = {
    ROLE_OWNER: [
        "catalog.add_product", "catalog.change_product", "catalog.delete_product", "catalog.view_product",
        "catalog.add_category", "catalog.change_category", "catalog.delete_category",
        "orders.view_order", "orders.change_order", "orders.add_coupon", "orders.change_coupon",
        "orders.delete_coupon", "orders.change_shippingconfig",
        "customers.view_customer", "customers.change_customer",
        "inventory.add_ingredient", "inventory.change_ingredient", "inventory.delete_ingredient",
        "inventory.view_ingredient", "inventory.add_recipe", "inventory.change_recipe",
        "inventory.view_recipe", "inventory.view_stockmovement",
        "production.add_productionday", "production.change_productionday",
        "production.add_productionslot", "production.change_productionslot",
        "production.view_productiontask", "production.change_productiontask",
        "finance.change_financesettings", "finance.view_expense", "finance.add_expense",
        "finance.view_otherincome", "finance.view_accountpayable", "finance.view_accountreceivable",
        "payments.view_paymenttransaction", "payments.change_paymenttransaction",
        "website.add_homecontent", "website.change_homecontent", "website.add_differentiator",
        "website.change_differentiator", "website.change_legalpage",
        "website.change_storeprofile", "website.change_faqitem",
        "marketing.change_galleryimage", "marketing.change_gallerycategory",
        "marketing.add_testimonial", "marketing.change_testimonial",
        "marketing.add_instagrampost", "marketing.change_instagrampost",
        "marketing.change_productreview",
        "core.view_auditlog", "core.change_appsetting",
        "accounts.view_reward", "accounts.add_reward", "accounts.change_reward", "accounts.delete_reward",
        "accounts.view_redemption", "accounts.change_redemption",
        "whatsapp.view_conversation", "whatsapp.change_conversation", "whatsapp.change_agentconfig",
        # Permissões complementares para que o proprietário conclua, pelo painel,
        # todas as operações comerciais sem depender do Django Admin.
        "catalog.view_category",
        "customers.add_customer", "customers.delete_customer",
        "inventory.add_stockmovement", "inventory.change_stockmovement",
        "finance.add_otherincome", "finance.change_otherincome", "finance.delete_otherincome",
        "finance.add_accountpayable", "finance.change_accountpayable",
        "finance.add_accountreceivable", "finance.change_accountreceivable",
        "finance.view_financecategory", "finance.add_financecategory",
        "finance.view_recurringexpense", "finance.add_recurringexpense",
    ],
    ROLE_ADMIN: [
        "catalog.add_product", "catalog.change_product", "catalog.view_product",
        "catalog.add_category", "catalog.change_category",
        "orders.view_order", "orders.change_order", "orders.add_coupon", "orders.change_coupon",
        "customers.view_customer", "customers.change_customer",
        "inventory.view_ingredient", "inventory.view_recipe",
        "production.view_productiontask",
        "website.change_homecontent", "website.change_differentiator",
        "marketing.change_galleryimage", "marketing.change_productreview",
        "core.view_auditlog",
        "accounts.view_reward", "accounts.change_reward", "accounts.view_redemption", "accounts.change_redemption",
        "whatsapp.view_conversation", "whatsapp.change_conversation",
    ],
    ROLE_ATTENDANT: [
        "catalog.view_product",
        "orders.view_order", "orders.change_order",
        "customers.view_customer", "customers.change_customer",
        "whatsapp.view_conversation", "whatsapp.change_conversation",
        "marketing.change_productreview",
    ],
    ROLE_PRODUCTION: [
        "catalog.view_product",
        "orders.view_order",
        "inventory.view_ingredient", "inventory.view_recipe", "inventory.view_stockmovement",
        "production.view_productiontask", "production.change_productiontask",
        "production.view_productiontask", "production.change_productionslot",
    ],
    ROLE_FINANCE: [
        "orders.view_order",
        "finance.change_financesettings", "finance.view_expense", "finance.add_expense",
        "finance.view_otherincome", "finance.view_accountpayable", "finance.view_accountreceivable",
        "payments.view_paymenttransaction", "payments.change_paymenttransaction",
    ],
    # Gerente: operação e consulta. Sem finanças restritas, sem configurações
    # técnicas, sem administração de usuários e sem integrações sensíveis.
    ROLE_MANAGER: [
        "catalog.view_product", "catalog.view_category",
        "orders.view_order", "orders.change_order",
        "customers.view_customer",
        "inventory.view_ingredient", "inventory.view_recipe", "inventory.view_stockmovement",
        "production.view_productiontask", "production.change_productiontask",
        "production.view_productionday", "production.view_productionslot",
    ],
}


def panel_permission_required(codename):
    """Exige `is_staff` e a permissão de modelo indicada."""

    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            user = request.user
            if not getattr(user, "can_access_panel", user.is_staff):
                raise PermissionDenied("Acesso restrito à equipe da doceria.")
            if not request.user.has_perm(codename):
                raise PermissionDenied("Você não tem permissão para esta área.")
            return view(request, *args, **kwargs)

        return wrapped

    return decorator


def ensure_roles():
    """Cria/atualiza grupos e permissões de forma idempotente."""
    created = 0
    for role_name, codenames in ROLE_DEFINITIONS.items():
        group, was_created = Group.objects.get_or_create(name=role_name)
        created += int(was_created)
        perms = []
        for codename in codenames:
            app_label, name = codename.split(".", 1)
            try:
                model = apps.get_model(app_label, name.split("_", 1)[1])
                permission = Permission.objects.get(
                    content_type__app_label=app_label,
                    content_type__model=model._meta.model_name,
                    codename=name,
                )
                perms.append(permission)
            except (LookupError, Permission.DoesNotExist):
                continue
        group.permissions.set(perms)
    return created
