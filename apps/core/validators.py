"""Validadores centrais reutilizados por formulários, serializers e serviços."""

from datetime import date
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _


def only_digits(value: str) -> str:
    """Remove formatação, mantendo apenas dígitos (telefone/CEP)."""

    return "".join(ch for ch in str(value or "") if ch.isdigit())


def validate_phone(value: str) -> str:
    """Exige DDD e entre 10 e 13 dígitos; devolve o valor original formatado."""

    digits = only_digits(value)
    if len(digits) < 10 or len(digits) > 13:
        raise ValidationError(_("Informe um telefone com DDD."))
    return value


def validate_cep(value: str) -> str:
    """CEP brasileiro: exatamente 8 dígitos após remover a formatação."""

    if len(only_digits(value)) != 8:
        raise ValidationError(_("Informe um CEP válido com 8 dígitos."))
    return value


def validate_future_date(value):
    """Impede datas passadas em agendamentos e entregas."""

    if value and value < date.today():
        raise ValidationError(_("A data não pode ser no passado."))
    return value


def validate_money(value) -> Decimal:
    """Converte para ``Decimal`` e rejeita valores negativos ou inválidos.

    Dinheiro nunca é ``float`` nesta aplicação: a conversão passa por ``str``
    para preservar a precisão decimal informada pelo usuário.
    """

    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError(_("Valor monetário inválido."))
    if amount < 0:
        raise ValidationError(_("O valor não pode ser negativo."))
    return amount
