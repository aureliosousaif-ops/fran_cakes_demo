"""Ferramentas controladas — única ponte entre o modelo de linguagem e o banco.

O modelo nunca recebe acesso ao ORM. Ele escolhe uma ferramenta pelo nome e envia
argumentos; este módulo valida tudo e devolve apenas dados cadastrados.
"""

from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.catalog.models import Category, Product
from apps.accounts.loyalty import award_points_for_order
from apps.catalog.options import price_for_option_ids
from apps.core.utils import money
from apps.orders.models import Order, OrderItem, ShippingConfig
from apps.production.services import available_slots

from .models import Conversation, HandoffRecord


def list_categories() -> dict:
    items = [
        {"id": c.pk, "name": c.name, "slug": c.slug}
        for c in Category.objects.filter(is_active=True).order_by("position")
    ]
    return {"categories": items, "found": len(items)}


def list_products(category_slug: str = "") -> dict:
    products = Product.objects.filter(is_available=True).select_related("category")
    if category_slug:
        products = products.filter(category__slug=category_slug)
    items = [
        {
            "id": p.pk,
            "name": p.name,
            "slug": p.slug,
            "price": str(p.price),
            "available": p.is_available,
            "lead_time_days": p.lead_time_days,
            "category": p.category.name if p.category else "",
        }
        for p in products.order_by("name")[:30]
    ]
    return {"products": items, "found": len(items)}


def get_product(slug: str = "") -> dict:
    product = Product.objects.filter(slug=slug).select_related("category").first()
    if not product:
        return {"error": "Produto não encontrado no cardápio."}
    groups = []
    for group in product.option_groups.prefetch_related("values").all():
        groups.append({
            "name": group.name,
            "required": group.is_required,
            "multiple": group.allows_multiple,
            "values": [
                {
                    "id": v.pk,
                    "name": v.name,
                    "price_delta": str(v.price_delta),
                    "available": v.is_available,
                }
                for v in group.values.filter(is_available=True)
            ],
        })
    return {
        "id": product.pk,
        "name": product.name,
        "description": product.short_description or product.description,
        "price": str(product.price),
        "available": product.is_available,
        "lead_time_days": product.lead_time_days,
        "sizes": product.sizes,
        "option_groups": groups,
        "category": product.category.name if product.category else "",
    }


def check_availability(product_id: int) -> dict:
    product = Product.objects.filter(pk=product_id).first()
    if not product:
        return {"error": "Produto não encontrado."}
    return {
        "name": product.name,
        "available": product.is_available,
        "lead_time_days": product.lead_time_days,
    }


def calculate_price(product_id: int, option_value_ids: list | None = None,
                    quantity: int = 1) -> dict:
    product = Product.objects.filter(pk=product_id).first()
    if not product:
        return {"error": "Produto não encontrado."}
    quantity = max(1, min(int(quantity or 1), 20))
    options, unit, price_error = price_for_option_ids(product, option_value_ids)
    if price_error:
        return {"error": price_error}
    return {
        "product": product.name,
        "unit_price": str(unit),
        "total": str(money(unit * quantity)),
        "quantity": quantity,
        "options": [o["name"] for o in options],
    }


def get_delivery_info() -> dict:
    config = ShippingConfig.get_solo()
    return {
        "pickup_available": config.pickup_enabled,
        "delivery_available": config.delivery_enabled,
        "delivery_fee": str(config.delivery_fee),
        "free_delivery_above": str(config.free_delivery_above),
        "pickup_instructions": config.pickup_instructions,
        "delivery_instructions": config.delivery_instructions,
    }


@transaction.atomic
def create_order(conversation: Conversation, customer_name: str, phone: str, product_id: int,
                 option_value_ids: list | None = None, quantity: int = 1,
                 desired_date: str = "", delivery_mode: str = "pickup",
                 notes: str = "") -> dict:
    """Cria pedido originado do WhatsApp com dados validados no backend."""
    product = Product.objects.filter(pk=product_id, is_available=True).first()
    if not product:
        return {"error": "Produto indisponível ou não encontrado."}
    if delivery_mode not in ("pickup", "delivery"):
        return {"error": "Modalidade inválida. Use pickup ou delivery."}

    options, unit_price, price_error = price_for_option_ids(product, option_value_ids)
    if price_error:
        return {"error": price_error}

    for group in product.option_groups.filter(is_required=True):
        if not any(o["group_name"] == group.name for o in options):
            return {"error": f"É obrigatório escolher uma opção de {group.name}."}

    quantity = max(1, min(int(quantity or 1), 20))
    from apps.inventory.services import stock_shortages_for_product

    shortages = stock_shortages_for_product(product, quantity)
    if shortages:
        return {"error": "Estoque insuficiente: " + "; ".join(shortages)}
    line_total = money(unit_price * quantity)

    parsed_date = None
    if desired_date:
        try:
            parsed_date = date.fromisoformat(desired_date)
            if parsed_date < date.today():
                return {"error": "A data desejada não pode ser no passado."}
        except ValueError:
            return {"error": "Data inválida. Use o formato AAAA-MM-DD."}

    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) < 10:
        return {"error": "Telefone inválido."}

    order = Order.objects.create(
        number=Order.generate_number(),
        source=Order.SOURCE_WHATSAPP,
        whatsapp_conversation=conversation,
        status=Order.STATUS_AWAITING_PAYMENT,
        customer_name=(customer_name or conversation.contact_name or "Cliente WhatsApp")[:150],
        email="",
        phone=phone[:20],
        delivery_mode=delivery_mode,
        desired_date=parsed_date,
        notes=notes[:500],
        subtotal=line_total,
        total=line_total,
    )
    OrderItem.objects.create(
        order=order,
        product=product,
        product_name=product.name,
        product_slug=product.slug,
        image=product.image.url if product.image else "",
        options=options,
        quantity=quantity,
        unit_price=unit_price,
        line_total=line_total,
    )
    award_points_for_order(order)
    return {
        "number": order.number,
        "status": order.get_status_display(),
        "total": str(order.total),
        "customer": order.customer_name,
    }


def get_order_status(reference: str, phone: str) -> dict:
    """Só revela dados se o telefone informado corresponder ao do pedido."""
    order = Order.objects.filter(number__iexact=(reference or "").strip()).first()
    if not order:
        return {"error": "Pedido não encontrado."}
    expected = "".join(ch for ch in order.phone if ch.isdigit())[-8:]
    provided = "".join(ch for ch in phone if ch.isdigit())[-8:]
    if not expected or expected != provided:
        return {"error": "Não foi possível validar o pedido com este telefone."}
    return {
        "number": order.number,
        "status": order.get_status_display(),
        "total": str(order.total),
        "created_at": order.created_at.strftime("%d/%m/%Y"),
    }


def handoff(conversation: Conversation, reason: str = "", by_user=None) -> dict:
    previous = conversation.state
    conversation.state = Conversation.STATE_HUMAN
    conversation.notes = (conversation.notes + f"\nTransferência: {reason}").strip()
    conversation.save(update_fields=["state", "notes", "updated_at"])
    HandoffRecord.objects.create(
        conversation=conversation,
        from_state=previous,
        to_state=Conversation.STATE_HUMAN,
        by_user=by_user,
        reason=(reason or "")[:500],
    )
    return {"state": conversation.state, "message": "Encaminhado para atendimento humano."}


# --- Aliases com os nomes exigidos no plano de expansão -----------------------
# As funções antigas permanecem intactas; estes nomes são os expostos ao modelo.


def consultar_produtos(category_slug: str = "") -> dict:
    return list_products(category_slug)


def consultar_preco(produto_id: int, option_value_ids: list | None = None,
                    quantity: int = 1) -> dict:
    return calculate_price(produto_id, option_value_ids, quantity)


def verificar_disponibilidade(produto_id: int) -> dict:
    return check_availability(produto_id)


def consultar_agenda(data: str = "") -> dict:
    target = date.today()
    if data:
        try:
            target = date.fromisoformat(data)
        except ValueError:
            return {"erro": "Data inválida. Use o formato AAAA-MM-DD."}
    return available_slots(target)


def calcular_orcamento(produto_id: int, option_value_ids: list | None = None,
                       quantidade: int = 1, entrega: bool = False) -> dict:
    product = Product.objects.filter(pk=int(produto_id)).first()
    if not product:
        return {"erro": "Produto não encontrado no cardápio cadastrado."}
    priced = calculate_price(produto_id, option_value_ids, quantidade)
    if "error" in priced:
        return priced
    config = ShippingConfig.get_solo()
    taxa = config.fee_for(money(priced["total"])) if entrega and config.delivery_enabled else money(0)
    return {
        "produto": product.name,
        "subtotal": priced["total"],
        "taxa_entrega": str(taxa),
        "total_estimado": str(money(money(priced["total"]) + taxa)),
        "prazo_dias": product.lead_time_days,
        "observacao": "Orçamento estimado. Não confirma pedido nem pagamento.",
    }


def criar_pedido_pendente(
    conversation: Conversation, customer_name: str, phone: str, product_id: int,
    option_value_ids: list | None = None, quantity: int = 1, desired_date: str = "",
    delivery_mode: str = "pickup", notes: str = "", confirmar: bool = False,
) -> dict:
    """Pedido pendente somente após confirmação explícita do interlocutor."""
    if not confirmar:
        return {"erro": "Pedido não criado: confirmação do cliente necessária."}
    return create_order(
        conversation, customer_name, phone, product_id, option_value_ids,
        quantity, desired_date, delivery_mode, notes,
    )


def consultar_status_pedido(reference: str, phone: str) -> dict:
    return get_order_status(reference, phone)


def solicitar_atendimento_humano(conversation: Conversation, motivo: str = "") -> dict:
    return handoff(conversation, motivo)


TOOLS = {
    "list_categories": list_categories,
    "list_products": list_products,
    "get_product": get_product,
    "check_availability": check_availability,
    "calculate_price": calculate_price,
    "get_delivery_info": get_delivery_info,
    "create_order": create_order,
    "get_order_status": get_order_status,
    "handoff": handoff,
    "consultar_produtos": consultar_produtos,
    "consultar_preco": consultar_preco,
    "verificar_disponibilidade": verificar_disponibilidade,
    "consultar_agenda": consultar_agenda,
    "calcular_orcamento": calcular_orcamento,
    "criar_pedido_pendente": criar_pedido_pendente,
    "consultar_status_pedido": consultar_status_pedido,
    "solicitar_atendimento_humano": solicitar_atendimento_humano,
}

TOOL_SCHEMAS = [
    {
        "name": "list_categories",
        "description": "Lista as categorias reais do cardápio.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "list_products",
        "description": "Lista produtos disponíveis. Pode filtrar por slug de categoria.",
        "parameters": {
            "type": "object",
            "properties": {"category_slug": {"type": "string"}},
            "additionalProperties": False,
        },
    },
    {
        "name": "get_product",
        "description": "Detalhes, preço, opções e prazo de um produto pelo slug.",
        "parameters": {
            "type": "object",
            "properties": {"slug": {"type": "string"}},
            "required": ["slug"],
            "additionalProperties": False,
        },
    },
    {
        "name": "check_availability",
        "description": "Verifica disponibilidade e prazo de um produto pelo id.",
        "parameters": {
            "type": "object",
            "properties": {"product_id": {"type": "integer"}},
            "required": ["product_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "calculate_price",
        "description": "Calcula preço real a partir de opções cadastradas. Nunca aceita preço do usuário.",
        "parameters": {
            "type": "object",
            "properties": {
                "product_id": {"type": "integer"},
                "option_value_ids": {"type": "array", "items": {"type": "integer"}},
                "quantity": {"type": "integer"},
            },
            "required": ["product_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_delivery_info",
        "description": "Informa retirada, entrega, taxa e instruções cadastradas.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "create_order",
        "description": "Registra um pedido real do WhatsApp após confirmar dados com o cliente.",
        "parameters": {
            "type": "object",
            "properties": {
                "customer_name": {"type": "string"},
                "phone": {"type": "string"},
                "product_id": {"type": "integer"},
                "option_value_ids": {"type": "array", "items": {"type": "integer"}},
                "quantity": {"type": "integer"},
                "desired_date": {"type": "string"},
                "delivery_mode": {"type": "string"},
                "notes": {"type": "string"},
            },
            "required": ["customer_name", "phone", "product_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_order_status",
        "description": "Consulta status do pedido mediante número e telefone cadastrado.",
        "parameters": {
            "type": "object",
            "properties": {"reference": {"type": "string"}, "phone": {"type": "string"}},
            "required": ["reference", "phone"],
            "additionalProperties": False,
        },
    },
    {
        "name": "handoff",
        "description": "Transfere a conversa para atendimento humano.",
        "parameters": {
            "type": "object",
            "properties": {"reason": {"type": "string"}},
            "additionalProperties": False,
        },
    },
    {
        "name": "consultar_produtos",
        "description": "Lista produtos reais cadastrados. Pode filtrar por slug de categoria.",
        "parameters": {
            "type": "object",
            "properties": {"category_slug": {"type": "string"}},
            "additionalProperties": False,
        },
    },
    {
        "name": "consultar_preco",
        "description": "Consulta preço real de um produto e opções cadastradas. Nunca aceita preço do usuário.",
        "parameters": {
            "type": "object",
            "properties": {
                "produto_id": {"type": "integer"},
                "option_value_ids": {"type": "array", "items": {"type": "integer"}},
                "quantity": {"type": "integer"},
            },
            "required": ["produto_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "verificar_disponibilidade",
        "description": "Verifica disponibilidade cadastrada e prazo de um produto pelo id.",
        "parameters": {
            "type": "object",
            "properties": {"produto_id": {"type": "integer"}},
            "required": ["produto_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "consultar_agenda",
        "description": "Consulta capacidade e horários disponíveis de produção em uma data.",
        "parameters": {
            "type": "object",
            "properties": {"data": {"type": "string"}},
            "additionalProperties": False,
        },
    },
    {
        "name": "calcular_orcamento",
        "description": "Calcula orçamento com preços e taxas reais. Não confirma pedido.",
        "parameters": {
            "type": "object",
            "properties": {
                "produto_id": {"type": "integer"},
                "option_value_ids": {"type": "array", "items": {"type": "integer"}},
                "quantidade": {"type": "integer"},
                "entrega": {"type": "boolean"},
            },
            "required": ["produto_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "criar_pedido_pendente",
        "description": "Cria pedido PENDENTE após confirmação do cliente. Nunca confirma pagamento.",
        "parameters": {
            "type": "object",
            "properties": {
                "customer_name": {"type": "string"},
                "phone": {"type": "string"},
                "product_id": {"type": "integer"},
                "option_value_ids": {"type": "array", "items": {"type": "integer"}},
                "quantity": {"type": "integer"},
                "desired_date": {"type": "string"},
                "delivery_mode": {"type": "string"},
                "notes": {"type": "string"},
                "confirmar": {"type": "boolean"},
            },
            "required": ["customer_name", "phone", "product_id", "confirmar"],
            "additionalProperties": False,
        },
    },
    {
        "name": "consultar_status_pedido",
        "description": "Consulta status real do pedido mediante número e telefone cadastrado.",
        "parameters": {
            "type": "object",
            "properties": {"reference": {"type": "string"}, "phone": {"type": "string"}},
            "required": ["reference", "phone"],
            "additionalProperties": False,
        },
    },
    {
        "name": "solicitar_atendimento_humano",
        "description": "Transfere a conversa para atendimento humano e registra o motivo.",
        "parameters": {
            "type": "object",
            "properties": {"motivo": {"type": "string"}},
            "additionalProperties": False,
        },
    },
]
