"""Rotas públicas do catálogo (cardápio e página de produto)."""

from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path("cardapio/", views.product_list, name="product_list"),
    path("produto/<slug:slug>/", views.product_detail, name="product_detail"),
]
