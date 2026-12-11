"""Context processors disponíveis para todos os templates.

O dicionário ``brand`` é a camada de apresentação dos dados da marca. Quando o
perfil editável no painel possui um valor, ele substitui o fallback de
``settings.BRAND``; campos vazios mantêm o valor do ambiente. Nenhuma
informação é inventada e nenhuma credencial é exposta.
"""

from urllib.parse import quote

from django.conf import settings

from apps.website.models import FaqItem, StoreProfile

# Campos do perfil que sobrescrevem diretamente o dicionário de marca.
_PROFILE_OVERRIDES = (
    "store_name", "email", "whatsapp_number", "whatsapp_message",
    "instagram_url", "address", "google_maps_url", "opening_hours",
)


def brand(request):
    """Expõe dados da marca, perfil editável e status real das integrações.

    Integrações sem credenciais são sinalizadas como ``False`` para que o
    frontend nunca sugira que estão ativas.
    """

    mp = settings.MERCADOPAGO
    wa = settings.WHATSAPP
    ai = settings.AI

    brand = dict(settings.BRAND)
    profile = StoreProfile.objects.filter(pk=1, is_active=True).first()
    if profile:
        for key in _PROFILE_OVERRIDES:
            value = getattr(profile, key, "")
            if value:
                brand[key] = value
        brand["description"] = profile.description
        brand["phone"] = profile.phone
        brand["facebook_url"] = profile.facebook_url
        brand["delivery_info"] = profile.delivery_info
        brand["banner_text"] = profile.banner_text
        brand["banner_url"] = profile.banner.url if profile.banner else ""

    number = "".join(ch for ch in brand.get("whatsapp_number", "") if ch.isdigit())
    brand["whatsapp_link"] = (
        f"https://wa.me/{number}?text={quote(brand.get('whatsapp_message', ''))}"
        if number
        else ""
    )
    brand["order_url"] = brand["whatsapp_link"] or "/cardapio/"
    brand["absolute_url"] = (
        brand["site_url"].rstrip("/") if brand.get("site_url")
        else request.build_absolute_uri("/").rstrip("/")
    )

    return {
        "brand": brand,
        "faq_items": FaqItem.objects.filter(is_active=True).order_by("position", "question"),
        "integrations": {
            "mercadopago": bool(mp["ACCESS_TOKEN"]),
            "whatsapp": bool(wa["ACCESS_TOKEN"] and wa["PHONE_NUMBER_ID"]),
            "ai": bool(ai["API_KEY"]),
        },
    }
