"""Validação de personalizações e cálculo de preço — sempre no backend.

O navegador nunca informa o preço final: ele envia apenas identificadores de
opções cadastradas. Aqui os valores são relidos do banco e recalculados.
"""

from datetime import date

from django.utils.translation import gettext_lazy as _

from apps.core.utils import money

from .models import OptionValue


def serialize_option(value) -> dict:
    return {
        "value_id": value.pk,
        "group_name": value.group.name,
        "name": value.name,
        "delta": str(value.price_delta),
    }


def legacy_size_option(product, size: str) -> dict | None:
    """Compatibilidade com produtos que ainda usam apenas `size_options`."""
    if not size or size not in product.sizes:
        return None
    return {"value_id": 0, "group_name": "Tamanho", "name": size, "delta": "0.00"}


def validate_selection(product, post_data):
    """Retorna ``(options, personalization, errors)``.

    ``options`` é uma lista de dicts serializáveis para a sessão.
    """
    errors: dict[str, str] = {}
    options: list[dict] = []

    groups = list(product.option_groups.prefetch_related("values").all())
    for group in groups:
        field = f"option_{group.pk}"
        if group.allows_multiple:
            raw_values = [v for v in post_data.getlist(field) if v]
        else:
            single = post_data.get(field)
            raw_values = [single] if single else []

        if group.is_required and not raw_values:
            errors[field] = _("Selecione uma opção para %(name)s.") % {"name": group.name}
            continue

        for raw in raw_values:
            try:
                value = OptionValue.objects.select_related("group").get(
                    pk=int(raw), group=group, is_available=True
                )
            except (TypeError, ValueError, OptionValue.DoesNotExist):
                errors[field] = _("Opção inválida em %(name)s.") % {"name": group.name}
                continue
            options.append(serialize_option(value))

    if not groups:
        legacy = legacy_size_option(product, post_data.get("size", "").strip())
        if legacy:
            options.append(legacy)

    desired_date = post_data.get("desired_date", "").strip()
    if desired_date:
        try:
            parsed = date.fromisoformat(desired_date)
            if parsed < date.today():
                errors["desired_date"] = _("A data desejada não pode ser no passado.")
        except ValueError:
            errors["desired_date"] = _("Informe uma data válida.")

    personalization = {
        "custom_text": post_data.get("custom_text", "").strip()[:120],
        "desired_date": desired_date[:10],
        "notes": post_data.get("notes", "").strip()[:500],
        "requires_quote": post_data.get("requires_quote", "").lower() in {"1", "true", "on", "sim"},
    }
    return options, personalization, errors


def calculate_unit_price(product, options: list[dict]):
    """Preço base + acréscimos cadastrados, arredondado corretamente."""
    from .pricing import calculate_unit_price as _calculate

    return _calculate(product.price, options)


def price_for_option_ids(product, option_value_ids) -> tuple[list[dict], object, str]:
    """Valida IDs de opções e devolve ``(options, unit_price, error)``.

    Única fonte da regra usada pelo agente de IA (WhatsApp) e pelo catálogo.
    O preço é sempre relido do banco — nunca recebido do navegador.
    """
    allowed = set(product.option_groups.values_list("id", flat=True))
    options: list[dict] = []
    for raw in option_value_ids or []:
        try:
            value_id = int(raw)
        except (TypeError, ValueError):
            return [], None, "Opção inválida."
        value = OptionValue.objects.select_related("group").filter(
            pk=value_id, is_available=True
        ).first()
        if not value or value.group_id not in allowed:
            return [], None, f"A opção informada não pertence a {product.name}."
        options.append(serialize_option(value))
    return options, calculate_unit_price(product, options), ""


def options_signature(options: list[dict], personalization: dict) -> str:
    """Assinatura estável para identificar itens iguais no carrinho."""
    import hashlib
    import json

    payload = {
        "options": sorted((o["value_id"], o["name"]) for o in options),
        "custom_text": personalization.get("custom_text", ""),
        "desired_date": personalization.get("desired_date", ""),
        "notes": personalization.get("notes", ""),
        "requires_quote": bool(personalization.get("requires_quote")),
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]
