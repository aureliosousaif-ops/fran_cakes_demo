"""URLs do painel administrativo."""

from django.urls import path

from apps.ai_lab import views as ai_lab_views
from apps.core.hierarchy import ROLE_DEVELOPER, role_required

from . import views
from .panel_config import CRUD_REGISTRY

app_name = "admin_panel"

urlpatterns = [
    path("login/", views.RateLimitedPanelLoginView.as_view(), name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("", views.dashboard, name="dashboard"),
    # Gerenciamento de contas e cargos (desenvolvedor/proprietário).
    path("usuarios/", views.user_list, name="user_list"),
    path("usuarios/novo/", views.user_create, name="user_create"),
    path("usuarios/<int:pk>/cargo/", views.user_role_confirm, name="user_role_confirm"),
    path("usuarios/<int:pk>/cargo/salvar/", views.user_role_update, name="user_role_update"),
    path("usuarios/<int:pk>/situacao/", views.user_toggle_active, name="user_toggle_active"),
    path("produtos/", views.product_list, name="product_list"),
    path("produtos/novo/", views.product_form, name="product_create"),
    path("produtos/<int:pk>/editar/", views.product_form, name="product_update"),
    path("produtos/<int:pk>/excluir/", views.product_delete, name="product_delete"),
    path("categorias/", views.category_list, name="category_list"),
    path("categorias/nova/", views.category_form, name="category_create"),
    path("categorias/<int:pk>/editar/", views.category_form, name="category_update"),
    path("categorias/<int:pk>/excluir/", views.category_delete, name="category_delete"),
    path("galeria/", views.gallery_list, name="gallery_list"),
    path("galeria/nova/", views.gallery_form, name="gallery_create"),
    path("galeria/<int:pk>/editar/", views.gallery_form, name="gallery_update"),
    path("galeria/<int:pk>/excluir/", views.gallery_delete, name="gallery_delete"),
    path("galeria/categorias/", views.gallery_category_list, name="gallery_category_list"),
    path("galeria/categorias/nova/", views.gallery_category_form, name="gallery_category_create"),
    path("galeria/categorias/<int:pk>/editar/", views.gallery_category_form, name="gallery_category_update"),
    path("galeria/categorias/<int:pk>/excluir/", views.gallery_category_delete, name="gallery_category_delete"),
    path("galeria/reordenar/", views.image_reorder, name="image_reorder"),
    path("avaliacoes/", views.review_list, name="review_list"),
    path("permissoes/", views.roles_view, name="roles"),
    path("fidelidade/resgates/", views.redemption_list, name="redemption_list"),
    path("fidelidade/resgates/<int:pk>/", views.redemption_update, name="redemption_update"),
    path("marketing/publico/", views.marketing_audience, name="marketing_audience"),
    path("marketing/publico.csv", views.marketing_audience_csv, name="marketing_audience_csv"),
    path("avaliacoes/<int:pk>/moderar/", views.review_moderate, name="review_moderate"),
    path("clientes/", views.customer_list, name="customer_list"),
    path("clientes/novo/", views.customer_form, name="customer_create"),
    path("clientes/<int:pk>/editar/", views.customer_form, name="customer_update"),
    path("clientes/<int:pk>/excluir/", views.customer_delete, name="customer_delete"),
    path("pedidos/", views.order_list, name="order_list"),
    path("pedidos/<int:pk>/", views.order_detail, name="order_detail"),
    path("pedidos/<int:pk>/status/", views.order_status_update, name="order_status_update"),
    path("auditoria/", views.audit_list, name="audit_list"),
    path("estoque/", views.inventory_list, name="inventory_list"),
    path("estoque/movimentacoes/", views.stock_movements, name="stock_movements"),
    path("estoque/movimentacoes/nova/", views.stock_movement_create, name="stock_movement_create"),
    path("estoque/receitas/formulario/", views.recipe_form, name="recipe_form"),
    path("estoque/receitas/<int:pk>/formulario/", views.recipe_form, name="recipe_form_edit"),
    path("producao/", views.production_agenda, name="production_agenda"),
    path("financeiro/", views.finance_dashboard, name="finance_dashboard"),
    path("financeiro/resultado/", views.finance_dre, name="finance_dre"),
    path("financeiro/pagamentos/<int:pk>/estornar/", views.payment_refund, name="payment_refund"),
    path("financeiro/despesas/", views.finance_expenses, name="finance_expenses"),
    path("financeiro/despesas/nova/", views.finance_expense_form, name="finance_expense_create"),
    path("financeiro/despesas/<int:pk>/editar/", views.finance_expense_form, name="finance_expense_update"),
    path("financeiro/despesas/<int:pk>/excluir/", views.finance_expense_delete, name="finance_expense_delete"),
    path("financeiro/entradas/", views.finance_incomes, name="finance_incomes"),
    path("financeiro/entradas/nova/", views.finance_income_form, name="finance_income_create"),
    path("financeiro/entradas/<int:pk>/editar/", views.finance_income_form, name="finance_income_update"),
    path("financeiro/entradas/<int:pk>/excluir/", views.finance_income_delete, name="finance_income_delete"),
    path("financeiro/contas/", views.finance_accounts, name="finance_accounts"),
    path("financeiro/contas/<int:pk>/pagar/", views.finance_account_pay, name="finance_account_pay"),
    path("financeiro/contas/<int:pk>/receber/", views.finance_account_receive, name="finance_account_receive"),
    path("financeiro/recorrencias/gerar/", views.finance_recurring_generate, name="finance_recurring_generate"),
    path("pedidos/<int:pk>/pago/", views.order_mark_paid, name="order_mark_paid"),
    path("whatsapp/", views.whatsapp_dashboard, name="whatsapp_dashboard"),
    path("whatsapp/conversas/", views.whatsapp_conversations, name="whatsapp_conversations"),
    path("whatsapp/conversas/<int:pk>/", views.whatsapp_conversation_detail, name="whatsapp_conversation_detail"),
    path("whatsapp/conversas/<int:pk>/assumir/", views.whatsapp_takeover, name="whatsapp_takeover"),
    path("whatsapp/conversas/<int:pk>/pausar/", views.whatsapp_pause, name="whatsapp_pause"),
    path("whatsapp/conversas/<int:pk>/retomar/", views.whatsapp_resume, name="whatsapp_resume"),
    path("whatsapp/conversas/<int:pk>/encerrar/", views.whatsapp_close, name="whatsapp_close"),
    path("whatsapp/configuracao/", views.whatsapp_config, name="whatsapp_config"),
    path("financeiro/pagamentos/", views.payment_history, name="payment_history"),
    path("financeiro/exportar.csv", views.finance_export_csv, name="finance_export_csv"),
    path("financeiro/exportar.pdf", views.finance_export_pdf, name="finance_export_pdf"),
    path("laboratorio-ia/", ai_lab_views.laboratorio, name="laboratorio"),
    path("laboratorio-ia/enviar/", ai_lab_views.laboratorio_enviar, name="laboratorio_enviar"),
    path("laboratorio-ia/nova/", ai_lab_views.laboratorio_nova, name="laboratorio_nova"),
    path("laboratorio-ia/<int:pk>/limpar/", ai_lab_views.laboratorio_limpar, name="laboratorio_limpar"),
]


# CRUDs genéricos (painel unificado)
for _entry in CRUD_REGISTRY:
    _key = _entry["key"]
    _base = _entry["url"]
    urlpatterns += [
        path(f"{_base}/", getattr(views, f"{_key}_list"), name=f"{_key}_list"),
        path(f"{_base}/novo/", getattr(views, f"{_key}_create"), name=f"{_key}_create"),
        path(f"{_base}/<int:pk>/editar/", getattr(views, f"{_key}_update"), name=f"{_key}_update"),
    ]
    if not _entry.get("singleton"):
        urlpatterns.append(
            path(f"{_base}/<int:pk>/excluir/", getattr(views, f"{_key}_delete"), name=f"{_key}_delete")
        )
    # Parâmetros do sistema são configuração técnica: somente DESENVOLVEDOR.
    if _key == "app_setting":
        for _pattern in urlpatterns[-4:]:
            _pattern.callback = role_required(ROLE_DEVELOPER)(_pattern.callback)


# RBAC: protege as views existentes por permissão de modelo.
# `painel_required` (is_staff) continua aplicado nas views; esta camada é aditiva.
from apps.core.roles import panel_permission_required  # noqa: E402

PROTECTED_VIEWS = {
    "finance_dashboard": "finance.view_expense",
    "finance_dre": "finance.view_expense",
    "finance_expenses": "finance.view_expense",
    "finance_expense_create": "finance.add_expense",
    "finance_expense_update": "finance.add_expense",
    "finance_expense_delete": "finance.add_expense",
    "finance_incomes": "finance.view_otherincome",
    "finance_income_create": "finance.add_otherincome",
    "finance_income_update": "finance.change_otherincome",
    "finance_income_delete": "finance.delete_otherincome",
    "finance_accounts": "finance.view_accountpayable",
    "finance_account_pay": "finance.view_accountpayable",
    "finance_account_receive": "finance.view_accountreceivable",
    "finance_recurring_generate": "finance.add_expense",
    "finance_export_csv": "finance.view_expense",
    "finance_export_pdf": "finance.view_expense",
    "payment_history": "finance.view_expense",
    "payment_refund": "payments.change_paymenttransaction",
    "inventory_list": "inventory.view_ingredient",
    "stock_movements": "inventory.view_stockmovement",
    "stock_movement_create": "inventory.add_stockmovement",
    "recipe_form": "inventory.add_recipe",
    "recipe_form_edit": "inventory.change_recipe",
    "production_agenda": "production.view_productiontask",
    "customer_list": "customers.view_customer",
    "customer_create": "customers.add_customer",
    "customer_update": "customers.change_customer",
    "customer_delete": "customers.delete_customer",
    "order_list": "orders.view_order",
    "order_detail": "orders.view_order",
    "order_status_update": "orders.change_order",
    "order_mark_paid": "orders.change_order",
    "product_list": "catalog.view_product",
    "product_create": "catalog.add_product",
    "product_update": "catalog.change_product",
    "product_delete": "catalog.delete_product",
    "category_list": "catalog.view_category",
    "category_create": "catalog.add_category",
    "category_update": "catalog.change_category",
    "category_delete": "catalog.delete_category",
    "audit_list": "core.view_auditlog",
    "gallery_list": "marketing.change_galleryimage",
    "gallery_create": "marketing.change_galleryimage",
    "gallery_update": "marketing.change_galleryimage",
    "gallery_delete": "marketing.change_galleryimage",
    "gallery_category_list": "marketing.change_gallerycategory",
    "gallery_category_create": "marketing.change_gallerycategory",
    "gallery_category_update": "marketing.change_gallerycategory",
    "gallery_category_delete": "marketing.change_gallerycategory",
    "review_list": "marketing.change_productreview",
    "review_moderate": "marketing.change_productreview",
    "whatsapp_dashboard": "whatsapp.view_conversation",
    "whatsapp_conversations": "whatsapp.view_conversation",
    "whatsapp_conversation_detail": "whatsapp.view_conversation",
    "whatsapp_takeover": "whatsapp.change_conversation",
    "whatsapp_pause": "whatsapp.change_conversation",
    "whatsapp_resume": "whatsapp.change_conversation",
    "whatsapp_close": "whatsapp.change_conversation",
    "whatsapp_config": "whatsapp.change_agentconfig",
    "laboratorio": "ai_lab.view_labconversation",
    "laboratorio_enviar": "ai_lab.view_labconversation",
    "laboratorio_nova": "ai_lab.add_labconversation",
    "laboratorio_limpar": "ai_lab.change_labconversation",
}

for _pattern in urlpatterns:
    _permission = PROTECTED_VIEWS.get(_pattern.name)
    if _permission:
        _pattern.callback = panel_permission_required(_permission)(_pattern.callback)
