"""Filtros de template da Fran Menezes Doceria."""

import bleach
from django import template
from django.utils.safestring import mark_safe

from apps.core.utils import format_brl

register = template.Library()


@register.filter
def brl(value):
    """Formata valores monetários como ``R$ 1.234,56``."""
    return format_brl(value)


LEGAL_ALLOWED_TAGS = [
    "p", "br", "strong", "b", "em", "i", "u", "h2", "h3", "h4",
    "ul", "ol", "li", "blockquote", "a",
]
LEGAL_ALLOWED_ATTRIBUTES = {"a": ["href", "title"]}
LEGAL_ALLOWED_PROTOCOLS = ["http", "https", "mailto"]


def sanitize_legal_html(value: str) -> str:
    """Remove scripts, eventos e URLs perigosas preservando formatação básica."""
    return bleach.clean(
        value or "",
        tags=LEGAL_ALLOWED_TAGS,
        attributes=LEGAL_ALLOWED_ATTRIBUTES,
        protocols=LEGAL_ALLOWED_PROTOCOLS,
        strip=True,
        strip_comments=True,
    )


@register.filter(name="legal_html")
def legal_html(value):
    return mark_safe(sanitize_legal_html(value))
