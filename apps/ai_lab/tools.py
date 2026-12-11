"""Ferramentas controladas do Laboratório do Agente IA.

O modelo nunca recebe ORM nem SQL: ele apenas escolhe uma destas funções e envia
argumentos. Toda informação é lida do banco e toda alteração passa pelas regras
de negócio do backend. A IA não confirma pagamentos, pedidos nem disponibilidade.
"""

from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.accounts.loyalty import award_points_for_order
from apps.catalog.models import Category, OptionValue, Product
from apps.catalog.options import price_for_option_ids
from apps.core.utils import money
from apps.inventory.models import Ingredient
from apps.orders.models import Order, OrderItem, ShippingConfig
from apps.production.services import available_slots, validate_capacity_for_date

from .models import LabConversation


def _produto(produto_id=None, nome=""):
    if produto_id:
        return Product.objects.filter(pk=int(produto_id)).first()
    term = (nome or "").strip()
    if not term:
        return None
    found = list(Product.objects.filter(name__icontains=term)[:5])
    if len(found) == 1:
        return found[0]
    return None


def _resolver_opcoes_por_nome(produto, nomes):
    """Converte nomes de opções citados pelo cliente em IDs cadastrados."""
    ids = []
    for raw in nomes or []:
        term = str(raw).strip().lower()
        if not term:
            continue
        matches = [
            value for value in OptionValue.objects.filter(
                group__in=produto.option_groups.all(), is_available=True,
                name__icontains=term,
            )[:5]
        ]
        if len(matches) != 1:
            return None, (
                "Opção não encontrada ou ambígua no cadastro: "
                f"{raw}. Consulte as opções do produto antes de continuar."
            )
        ids.append(matches[0].pk)
    return ids, None


def _opcoes(produto, option_value_ids=None, opcoes_nomes=None):
    ids = list(option_value_ids or [])
    if opcoes_nomes:
        resolved, error = _resolver_opcoes_por_nome(produto, opcoes_nomes)
        if error:
            return None, None, error
        ids += resolved
    options, unit, error = price_for_option_ids(produto, ids)
    if error:
        return None, None, error
    return options, unit, None


def consultar_produtos(categoria: str = "", apenas_disponiveis: bool = True) -> dict:
    products = Product.objects.select_related("category").all()
    if categoria:
        products = products.filter(category__slug=categoria)
    if apenas_disponiveis:
        products = products.filter(is_available=True)
    items = [
        {
            "id": p.pk,
            "nome": p.name,
            "categoria": p.category.name if p.category else "",
            "preco": str(p.price),
            "disponivel": p.is_available,
        }
        for p in products.order_by("name")[:30]
    ]
    return {"produtos": items, "quantidade": len(items)}


def consultar_categorias() -> dict:
    items = [
        {"id": c.pk, "nome": c.name, "slug": c.slug}
        for c in Category.objects.filter(is_active=True).order_by("position", "name")
    ]
    return {"categorias": items, "quantidade": len(items)}


def consultar_preco(produto_id: int | None = None, nome: str = "",
                    opcoes: list | None = None, opcoes_nomes: list | None = None,
                    quantidade: int = 1) -> dict:
    product = _produto(produto_id, nome)
    if not product:
        return {"erro": "Produto não encontrado no cardápio cadastrado."}
    _, unit, error = _opcoes(product, opcoes, opcoes_nomes)
    if error:
        return {"erro": error}
    quantity = max(1, min(int(quantidade or 1), 20))
    return {
        "produto": product.name,
        "preco_unitario": str(unit),
        "total": str(money(unit * quantity)),
        "quantidade": quantity,
        "observacao": "Valor calculado pelo sistema a partir do cadastro real.",
    }


def consultar_estoque(ingrediente: str = "") -> dict:
    items = Ingredient.objects.filter(is_active=True)
    if ingrediente:
        items = items.filter(name__icontains=ingrediente)
    data = [
        {
            "nome": item.name,
            "quantidade": str(item.quantity),
            "unidade": item.unit,
            "minimo": str(item.min_quantity),
            "disponivel": str(item.available_quantity),
            "estoque_baixo": item.is_low_stock,
        }
        for item in items.order_by("name")[:30]
    ]
    return {"ingredientes": data, "quantidade": len(data)}


def consultar_disponibilidade(produto_id: int | None = None, nome: str = "") -> dict:
    product = _produto(produto_id, nome)
    if not product:
        return {"erro": "Produto não encontrado no cardápio cadastrado."}
    return {
        "produto": product.name,
        "disponivel": product.is_available,
        "prazo_dias": product.lead_time_days,
        "observacao": "Disponibilidade lida do cadastro atual.",
    }


def consultar_agenda(data: str = "") -> dict:
    target = date.today()
    if data:
        try:
            target = date.fromisoformat(data)
        except ValueError:
            return {"erro": "Data inválida. Use o formato AAAA-MM-DD."}
    return available_slots(target)


def calcular_orcamento(produto_id: int, opcoes: list | None = None,
                       opcoes_nomes: list | None = None, quantidade: int = 1,
                       entrega: bool = False) -> dict:
    if not produto_id:
        return {"erro": "produto_id é obrigatório. Use consultar_produtos para obter o ID."}
    product = Product.objects.filter(pk=int(produto_id)).first()
    if not product:
        return {"erro": "Produto não encontrado no cardápio cadastrado."}
    _, unit, error = _opcoes(product, opcoes, opcoes_nomes)
    if error:
        return {"erro": error}
    quantity = max(1, min(int(quantidade or 1), 20))
    subtotal = money(unit * quantity)
    config = ShippingConfig.get_solo()
    taxa = config.fee_for(subtotal) if entrega and config.delivery_enabled else money(0)
    return {
        "produto": product.name,
        "quantidade": quantity,
        "subtotal": str(subtotal),
        "taxa_entrega": str(taxa),
        "total_estimado": str(money(subtotal + taxa)),
        "prazo_dias": product.lead_time_days,
        "observacao": "Orçamento estimado. Não confirma pedido nem pagamento.",
    }


@transaction.atomic
def criar_pedido_pendente(
    conversation: LabConversation, nome: str, telefone: str, produto_id: int,
    opcoes: list | None = None, opcoes_nomes: list | None = None,
    quantidade: int = 1, data_desejada: str = "",
    modalidade: str = "pickup", observacoes: str = "", confirmar: bool = False,
) -> dict:
    """Cria pedido pendente real, somente após confirmação explícita do interlocutor."""
    if not confirmar:
        return {
            "erro": "Pedido não criado: é necessária a confirmação do cliente antes de registrar."
        }
    if not produto_id:
        return {"erro": "produto_id é obrigatório. Use consultar_produtos para obter o ID."}

    product = Product.objects.filter(pk=int(produto_id), is_available=True).first()
    if not product:
        return {"erro": "Produto indisponível ou não encontrado."}
    if modalidade not in ("pickup", "delivery"):
        return {"erro": "Modalidade inválida. Use pickup ou delivery."}

    options, unit, error = _opcoes(product, opcoes, opcoes_nomes)
    if error:
        return {"erro": error}
    for group in product.option_groups.filter(is_required=True):
        if not any(o["group_name"] == group.name for o in options):
            return {"erro": f"É obrigatório escolher uma opção de {group.name}."}

    quantity = max(1, min(int(quantidade or 1), 20))
    from apps.inventory.services import stock_shortages_for_product

    shortages = stock_shortages_for_product(product, quantity)
    if shortages:
        return {"erro": "Estoque insuficiente: " + "; ".join(shortages)}
    total = money(unit * quantity)

    parsed_date = None
    if data_desejada:
        try:
            parsed_date = date.fromisoformat(data_desejada)
        except ValueError:
            return {"erro": "Data inválida. Use o formato AAAA-MM-DD."}
        try:
            validate_capacity_for_date(parsed_date, quantity)
        except ValidationError as exc:
            return {"erro": "; ".join(exc.messages)}

    digits = "".join(ch for ch in telefone if ch.isdigit())
    if len(digits) < 10:
        return {"erro": "Telefone inválido. Informe telefone com DDD."}

    order = Order.objects.create(
        number=Order.generate_number(),
        source=Order.SOURCE_ADMIN,
        status=Order.STATUS_AWAITING_PAYMENT,
        customer_name=(nome or "Cliente do laboratório")[:150],
        email="",
        phone=telefone[:20],
        delivery_mode=modalidade,
        desired_date=parsed_date,
        notes=(observacoes or "")[:500],
        subtotal=total,
        total=total,
    )
    OrderItem.objects.create(
        order=order,
        product=product,
        product_name=product.name,
        product_slug=product.slug,
        image=product.image.url if product.image else "",
        options=options,
        quantity=quantity,
        unit_price=unit,
        line_total=total,
    )
    award_points_for_order(order)
    return {
        "numero": order.number,
        "status": order.get_status_display(),
        "total": str(order.total),
        "observacao": "Pedido registrado como pendente. Pagamento não foi confirmado.",
    }


def consultar_status_pedido(numero: str, telefone: str = "") -> dict:
    order = Order.objects.filter(number__iexact=(numero or "").strip()).first()
    if not order:
        return {"erro": "Pedido não encontrado."}
    if telefone:
        expected = "".join(ch for ch in order.phone if ch.isdigit())[-8:]
        provided = "".join(ch for ch in telefone if ch.isdigit())[-8:]
        if not expected or expected != provided:
            return {"erro": "Telefone não corresponde ao pedido informado."}
    return {
        "numero": order.number,
        "status": order.get_status_display(),
        "total": str(order.total),
        "criado_em": order.created_at.strftime("%d/%m/%Y"),
    }


def coletar_dados_cliente(conversation, nome: str = "", telefone: str = "",
                          email: str = "", preferencias: str = "") -> dict:
    """Guarda dados do cliente apenas nesta conversa (isolamento por conversa)."""
    data = dict(conversation.customer_data or {})
    for key, value in (
        ("nome", nome), ("telefone", telefone), ("email", email),
        ("preferencias", preferencias),
    ):
        if value:
            data[key] = str(value)[:200]
    conversation.customer_data = data
    conversation.save(update_fields=["customer_data", "updated_at"])
    return {"cliente": data, "observacao": "Dados salvos somente nesta conversa."}


def encaminhar_humano(motivo: str = "") -> dict:
    return {
        "encaminhado": True,
        "mensagem": "A atendente humana será acionada.",
        "motivo": motivo[:200],
    }


TOOLS = {
    "consultar_produtos": consultar_produtos,
    "consultar_categorias": consultar_categorias,
    "consultar_preco": consultar_preco,
    "consultar_estoque": consultar_estoque,
    "consultar_disponibilidade": consultar_disponibilidade,
    "consultar_agenda": consultar_agenda,
    "calcular_orcamento": calcular_orcamento,
    "criar_pedido_pendente": criar_pedido_pendente,
    "consultar_status_pedido": consultar_status_pedido,
    "encaminhar_humano": encaminhar_humano,
    "coletar_dados_cliente": coletar_dados_cliente,
}


def _schema(name, description, properties=None, required=None):
    return {
        "name": name,
        "description": description,
        "parameters": {
            "type": "object",
            "properties": properties or {},
            "required": required or [],
            "additionalProperties": False,
        },
    }


TOOL_SCHEMAS = [
    _schema("consultar_produtos", "Lista produtos reais cadastrados. Pode filtrar por slug de categoria.", {
        "categoria": {"type": "string"},
        "apenas_disponiveis": {"type": "boolean"},
    }),
    _schema("consultar_categorias", "Lista categorias reais ativas."),
    _schema("consultar_preco", "Consulta preço real de um produto, opcionalmente com opções e quantidade.", {
        "produto_id": {"type": "integer"},
        "nome": {"type": "string"},
        "opcoes": {"type": "array", "items": {"type": "integer"}},
        "opcoes_nomes": {"type": "array", "items": {"type": "string"}},
        "quantidade": {"type": "integer"},
    }),
    _schema("consultar_estoque", "Consulta quantidades reais de ingredientes. Nunca inventa estoque.", {
        "ingrediente": {"type": "string"},
    }),
    _schema("consultar_disponibilidade", "Verifica disponibilidade cadastrada e prazo de um produto.", {
        "produto_id": {"type": "integer"},
        "nome": {"type": "string"},
    }),
    _schema("consultar_agenda", "Consulta capacidade e horários disponíveis de produção em uma data.", {
        "data": {"type": "string"},
    }),
    _schema("calcular_orcamento", "Calcula orçamento com preços e taxas reais. Não confirma pedido.", {
        "produto_id": {"type": "integer"},
        "opcoes": {"type": "array", "items": {"type": "integer"}},
        "opcoes_nomes": {"type": "array", "items": {"type": "string"}},
        "quantidade": {"type": "integer"},
        "entrega": {"type": "boolean"},
    }, ["produto_id"]),
    _schema(
        "criar_pedido_pendente",
        "Cria um pedido PENDENTE no sistema. Só use após o cliente confirmar todos os dados. "
        "Nunca confirma pagamento.",
        {
            "nome": {"type": "string"},
            "telefone": {"type": "string"},
            "produto_id": {"type": "integer"},
            "opcoes": {"type": "array", "items": {"type": "integer"}},
            "opcoes_nomes": {"type": "array", "items": {"type": "string"}},
            "quantidade": {"type": "integer"},
            "data_desejada": {"type": "string"},
            "modalidade": {"type": "string"},
            "observacoes": {"type": "string"},
            "confirmar": {"type": "boolean"},
        },
        ["nome", "telefone", "produto_id", "confirmar"],
    ),
    _schema("consultar_status_pedido", "Consulta status real do pedido. Exige número e telefone cadastrado.", {
        "numero": {"type": "string"},
        "telefone": {"type": "string"},
    }, ["numero", "telefone"]),
    _schema("encaminhar_humano", "Encaminha a conversa para atendimento humano.", {
        "motivo": {"type": "string"},
    }),
    _schema("coletar_dados_cliente", "Guarda nome/telefone/preferências apenas nesta conversa.", {
        "nome": {"type": "string"},
        "telefone": {"type": "string"},
        "email": {"type": "string"},
        "preferencias": {"type": "string"},
    }),
]
