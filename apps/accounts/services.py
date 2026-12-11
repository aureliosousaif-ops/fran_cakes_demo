"""Serviços de privacidade (LGPD): exportação e anonimização de dados."""

import json
from datetime import datetime

from django.db import transaction
from django.utils import timezone

from apps.customers.models import Customer
from apps.marketing.models import ProductReview
from apps.orders.models import Order

from .models import Address, Consent, Favorite, LoyaltyAccount


def _serialize(value):
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _model_rows(queryset, fields):
    return [
        {field: _serialize(getattr(row, field)) for field in fields}
        for row in queryset
    ]


def export_user_data(user) -> dict:
    """Devolve todos os dados pessoais do titular em formato serializável."""
    customer = Customer.objects.filter(user=user).first()
    orders = Order.objects.filter(customer=customer) if customer else Order.objects.none()
    return {
        "exportado_em": timezone.now().isoformat(),
        "conta": {
            "nome": user.name,
            "email": user.email,
            "telefone": user.phone,
            "criado_em": user.date_joined.isoformat(),
        },
        "cliente": (
            {
                "nome": customer.name,
                "email": customer.email,
                "telefone": customer.phone,
                "endereco": customer.address,
                "cidade": customer.city,
                "estado": customer.state,
                "aceita_comunicacoes": customer.accepts_marketing,
            }
            if customer
            else None
        ),
        "enderecos": _model_rows(
            Address.objects.filter(user=user),
            ("label", "recipient", "phone", "cep", "address", "complement", "city", "state"),
        ),
        "pedidos": [
            {
                "numero": order.number,
                "status": order.status,
                "total": _serialize(order.total),
                "criado_em": order.created_at.isoformat(),
                "itens": [
                    {"produto": item.product_name, "quantidade": item.quantity, "total": _serialize(item.line_total)}
                    for item in order.items.all()
                ],
            }
            for order in orders.prefetch_related("items")
        ],
        "favoritos": [
            {"produto": fav.product.name} for fav in Favorite.objects.filter(user=user).select_related("product")
        ],
        "consentimentos": _model_rows(
            Consent.objects.filter(user=user), ("kind", "accepted", "accepted_at")
        ),
        "fidelidade": (
            {
                "pontos": account.points,
                "pontos_acumulados": account.lifetime_points,
                "movimentacoes": _model_rows(account.transactions.all(), ("points", "reason", "created_at")),
            }
            if LoyaltyAccount.objects.filter(user=user).exists()
            else None
        ),
        "avaliacoes": _model_rows(
            ProductReview.objects.filter(user=user), ("rating", "comment", "is_approved", "created_at")
        ),
    }


@transaction.atomic
def anonymize_user(user) -> None:
    """Anonimiza o titular preservando registros financeiros dos pedidos.

    Pedidos mantêm valores e status (obrigação fiscal), mas perdem identificadores
    pessoais. Dados auxiliares (endereços, favoritos, consentimentos) são removidos.
    """
    pk = user.pk
    anonymous_email = f"anonimizado-{pk}@invalid.local"

    Address.objects.filter(user=user).delete()
    Favorite.objects.filter(user=user).delete()
    Consent.objects.filter(user=user).delete()
    LoyaltyAccount.objects.filter(user=user).delete()

    ProductReview.objects.filter(user=user).update(user=None, customer=None)

    Customer.objects.filter(user=user).update(
        user=None,
        name="Cliente anonimizado",
        email=anonymous_email,
        phone="",
        address="",
        complement="",
        cep="",
        city="",
        state="",
        notes="",
        accepts_marketing=False,
    )

    customer = Customer.objects.filter(email=anonymous_email).first()
    Order.objects.filter(customer=customer).update(
        customer_name="Cliente anonimizado",
        email=anonymous_email,
        phone="",
        cep="",
        address="",
        complement="",
        city="",
        state="",
        notes="",
        lgpd_accepted=False,
    )
    Order.objects.filter(email=user.email).exclude(customer=customer).update(
        customer_name="Cliente anonimizado",
        email=anonymous_email,
        phone="",
        address="",
        notes="",
    )

    user.email = anonymous_email
    user.name = "Cliente anonimizado"
    user.phone = ""
    user.is_active = False
    user.set_unusable_password()
    user.save(update_fields=["email", "name", "phone", "is_active", "password"])


def export_as_json(user) -> str:
    return json.dumps(export_user_data(user), ensure_ascii=False, indent=2)
