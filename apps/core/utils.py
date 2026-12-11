"""Utilitários compartilhados entre os módulos."""

from decimal import Decimal, ROUND_HALF_UP

from django.utils.text import slugify as django_slugify


def to_decimal(value) -> Decimal:
    """Converte valores monetários com segurança (vírgula ou ponto decimal)."""
    if isinstance(value, Decimal):
        return value
    text = str(value or "0").strip().replace("R$", "").replace(" ", "")
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".")
    return Decimal(text)


def money(value) -> Decimal:
    """Arredonda para 2 casas decimais usando arredondamento comercial."""
    return to_decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def format_brl(value) -> str:
    """Retorna o valor formatado como moeda brasileira (para exibição)."""
    from django.utils.formats import number_format

    return f"R$ {number_format(money(value), decimal_pos=2)}"


def unique_slug(model, source: str, max_length: int = 100) -> str:
    """Gera um slug único para um modelo, acrescentando sufixo numérico."""
    base = django_slugify(source)[:max_length] or "item"
    slug = base
    counter = 1
    while model.objects.filter(slug=slug).exists():
        suffix = f"-{counter}"
        slug = f"{base[: max_length - len(suffix)]}{suffix}"
        counter += 1
    return slug
