"""Sugestão de preço de venda baseada em custo real e margem configurável."""

from decimal import Decimal

from apps.core.models import AppSetting
from apps.core.utils import money


def margin_percent() -> Decimal:
    try:
        return max(Decimal("0"), Decimal(AppSetting.get("pricing_margin_percent", "30")))
    except Exception:
        return Decimal("30")


def manual_price_allowed() -> bool:
    return AppSetting.get("pricing_manual_price_allowed", "true").lower() in {"1", "true", "sim", "on"}


def suggested_price(product) -> Decimal | None:
    """Preço sugerido = custo unitário × (1 + margem). Nunca sobrescreve o preço manual."""
    recipe = getattr(product, "recipe", None)
    if not recipe or not recipe.is_active:
        return None
    cost = recipe.cost_per_unit
    if not cost or cost <= 0:
        return None
    return money(cost * (Decimal("1") + margin_percent() / Decimal("100")))
