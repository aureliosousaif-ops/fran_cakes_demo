"""Rotas públicas de carrinho, checkout e acompanhamento."""

from django.urls import path

from . import views

app_name = "orders"

urlpatterns = [
    path("carrinho/", views.cart_detail, name="cart_detail"),
    path("carrinho/quantidade/", views.cart_count, name="cart_count"),
    path("carrinho/adicionar/<int:product_id>/", views.cart_add, name="cart_add"),
    path("carrinho/atualizar/", views.cart_update, name="cart_update"),
    path("carrinho/remover/", views.cart_remove, name="cart_remove"),
    path("carrinho/cupom/aplicar/", views.cart_apply_coupon, name="cart_apply_coupon"),
    path("carrinho/cupom/remover/", views.cart_clear_coupon, name="cart_clear_coupon"),
    path("carrinho/entrega/", views.cart_set_delivery, name="cart_set_delivery"),
    path("checkout/", views.checkout, name="checkout"),
    path("pedido/<uuid:token>/", views.order_confirmation, name="order_confirmation"),
    path("pedido/<uuid:token>/detalhes/", views.order_detail, name="order_detail"),
    path("rastrear/<uuid:token>/", views.order_tracking, name="order_tracking"),
]
