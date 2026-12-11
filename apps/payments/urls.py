"""Rotas de retorno do checkout e webhooks de pagamento."""

from django.urls import path

from . import views

app_name = "payments"

urlpatterns = [
    # "resultado" precisa ser resolvido antes do curinga de método.
    path("pagamento/<uuid:token>/resultado/", views.payment_result, name="result"),
    path("pagamento/<uuid:token>/<str:method>/", views.payment_start, name="payment_start"),
    path("webhooks/mercadopago/", views.webhook, name="webhook"),
]
