"""Cálculos monetários do catálogo."""

from apps.core.utils import money


def calculate_unit_price(base_price, options: list[dict]):
    """Preço base do produto somado aos acréscimos das opções selecionadas."""
    total = money(base_price)
    for option in options or []:
        total += money(option.get("delta", 0))
    return money(total)
