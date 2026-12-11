"""Cálculo de frete por CEP com regras configuráveis no backend.

Integrações com transportadoras exigem credenciais externas; enquanto não há
provedor configurado, usa-se a taxa base de `ShippingConfig` e regras por prefixo
de CEP cadastradas em `AppSetting` (`delivery_zip_rules`, JSON).
"""

import json
from decimal import Decimal, InvalidOperation

from apps.core.models import AppSetting
from apps.core.utils import money

from .models import ShippingConfig


def zip_rules() -> list:
    raw = AppSetting.get("delivery_zip_rules", "[]")
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return []
    return data if isinstance(data, list) else []


def fee_for_cep(cep: str, subtotal: Decimal) -> Decimal:
    config = ShippingConfig.get_solo()
    if config.free_delivery_above and Decimal(subtotal or 0) >= config.free_delivery_above:
        return money(0)

    digits = "".join(ch for ch in (cep or "") if ch.isdigit())
    best_prefix, best_fee = "", config.delivery_fee
    for rule in zip_rules():
        prefix = "".join(ch for ch in str(rule.get("prefix", "")) if ch.isdigit())
        if not prefix or not digits.startswith(prefix):
            continue
        if len(prefix) <= len(best_prefix):
            continue
        try:
            best_fee = Decimal(str(rule.get("fee", "0")))
            best_prefix = prefix
        except (InvalidOperation, TypeError, ValueError):
            continue
    return money(best_fee)
