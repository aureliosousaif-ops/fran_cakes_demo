"""Rotas da API v1."""

from django.urls import path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.authtoken.views import obtain_auth_token

from apps.catalog.api_views import (
    CategoryListView,
    FeaturedProductListView,
    ProductDetailView,
    ProductListView,
)
from apps.core.api_views import AuditLogListView, MeView, UserListView, UserRoleUpdateView
from apps.finance.api_views import FinanceSummaryView
from apps.production.api_views import AvailableSlotsView
from apps.orders.api_views import (
    CartAddView,
    CartCouponView,
    CartDeliveryView,
    CartRemoveView,
    CartView,
    CheckoutView,
    CustomerDetailView,
    CustomerListView,
    OrderDetailView,
    OrderListView,
)

app_name = "api"

urlpatterns = [
    # Autenticação
    path("auth/token/", obtain_auth_token, name="token"),
    path("auth/me/", MeView.as_view(), name="me"),

    # Catálogo (público)
    path("categorias/", CategoryListView.as_view(), name="categories"),
    path("produtos/", ProductListView.as_view(), name="products"),
    path("produtos/destaques/", FeaturedProductListView.as_view(), name="featured-products"),
    path("produtos/<slug:slug>/", ProductDetailView.as_view(), name="product-detail"),

    # Carrinho e checkout (públicos, baseados em sessão)
    path("carrinho/", CartView.as_view(), name="cart"),
    path("carrinho/adicionar/", CartAddView.as_view(), name="cart-add"),
    path("carrinho/remover/<str:key>/", CartRemoveView.as_view(), name="cart-remove"),
    path("carrinho/cupom/", CartCouponView.as_view(), name="cart-coupon"),
    path("carrinho/entrega/", CartDeliveryView.as_view(), name="cart-delivery"),
    path("checkout/", CheckoutView.as_view(), name="checkout"),

    # Administração (somente equipe)
    path("pedidos/", OrderListView.as_view(), name="orders"),
    path("pedidos/<int:pk>/", OrderDetailView.as_view(), name="order-detail"),
    path("clientes/", CustomerListView.as_view(), name="customers"),
    path("clientes/<int:pk>/", CustomerDetailView.as_view(), name="customer-detail"),
    path("auditoria/", AuditLogListView.as_view(), name="audit"),
    # Usuários/cargos: mesma hierarquia do painel, validada no servidor.
    path("usuarios/", UserListView.as_view(), name="users"),
    path("usuarios/<int:pk>/cargo/", UserRoleUpdateView.as_view(), name="user-role"),
    path("producao/slots/", AvailableSlotsView.as_view(), name="available-slots"),
    path("financeiro/resumo/", FinanceSummaryView.as_view(), name="finance-summary"),

    # Documentação
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="api:schema"), name="docs"),
]
