"""Orquestração do agente.

Modo IA: usa function calling com um único conjunto de ferramentas controladas.
Modo básico (sem chave de modelo): responde por palavras-chave consultando exatamente
as mesmas ferramentas — nenhum dado é inventado em nenhum dos dois modos.
"""

import logging

import requests
from django.conf import settings
from django.utils import timezone

from . import client
from .models import AgentConfig, Conversation, Message, ToolInvocation
from .tools import TOOLS, TOOL_SCHEMAS

logger = logging.getLogger(__name__)


def send_reply(conversation: Conversation, text: str) -> bool:
    """Envia pelo Cloud API e registra a mensagem apenas se o envio succeed."""
    try:
        client.send_text(conversation.phone, text)
    except client.WhatsAppNotConfigured:
        return False
    except requests.RequestException as exc:
        logger.warning("Falha ao enviar mensagem WhatsApp: %s", exc)
        return False

    Message.objects.create(
        conversation=conversation,
        direction=Message.DIRECTION_OUT,
        sender="bot",
        body=text,
    )
    conversation.last_message_at = timezone.now()
    conversation.save(update_fields=["last_message_at", "updated_at"])
    return True


def _llm_message(conversation: Conversation, text: str, extra_messages=None):
    from apps.ai_lab import groq_client

    use_groq = groq_client.is_configured()
    ai = settings.AI
    if not use_groq and not ai.get("API_KEY"):
        return None

    config = AgentConfig.get_solo()
    history = list(conversation.messages.order_by("-created_at")[:12])[::-1]
    messages = [
        {
            "role": "system",
            "content": (
                config.persona_instructions
                + " Responda sempre em português do Brasil, de forma curta e natural. "
                + "Use ferramentas para qualquer informação sobre cardápio, preços, "
                + "disponibilidade, prazos, entrega ou pedidos. Se os dados não existirem, "
                + "diga que não sabe e ofereça transferência para atendimento humano. "
                + "Para registrar pedidos use SOMENTE criar_pedido_pendente com confirmar=true, "
                + "após o cliente confirmar nome, telefone, item e opções. Nunca confirme pagamento."
            ),
        }
    ]
    for msg in history:
        messages.append({
            "role": "user" if msg.direction == Message.DIRECTION_IN else "assistant",
            "content": msg.body,
        })
    # Contexto do cliente (isolado por conversa) — nunca dados de outro cliente.
    customer = conversation.customer
    if customer:
        messages.append({
            "role": "system",
            "content": (
                f"Cliente identificado: {customer.name}. Telefone: {customer.phone or 'não informado'}. "
                f"Pedidos anteriores: {customer.total_orders}. "
                "Use esses dados apenas para esta conversa; nunca mencione outros clientes."
            ),
        })
    messages.append({"role": "user", "content": text})
    if extra_messages:
        messages.extend(extra_messages)

    if use_groq:
        return groq_client.call(messages, tools=TOOL_SCHEMAS)

    base = (ai.get("BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    payload = {
        "model": ai.get("MODEL", "gpt-4o-mini"),
        "messages": messages,
        "temperature": 0.4,
        "tools": [{"type": "function", "function": schema} for schema in TOOL_SCHEMAS],
        "tool_choice": "auto",
    }
    response = requests.post(
        f"{base}/chat/completions",
        headers={
            "Authorization": f"Bearer {ai['API_KEY']}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=25,
    )
    response.raise_for_status()
    data = response.json()
    return data["choices"][0]["message"]


def execute_tool(conversation: Conversation, name: str, arguments: dict):
    tool = TOOLS.get(name)
    if not tool:
        result = {"error": f"Ferramenta desconhecida: {name}"}
        ToolInvocation.objects.create(
            conversation=conversation, tool=name, arguments=arguments, result=result,
            error="ferramenta inexistente",
        )
        return result

    args = dict(arguments or {})
    try:
        import inspect

        if "conversation" in inspect.signature(tool).parameters:
            result = tool(conversation=conversation, **args)
        else:
            result = tool(**args)
        ToolInvocation.objects.create(
            conversation=conversation, tool=name, arguments=args, result=result
        )
    except Exception as exc:  # nunca expõe exceção ao modelo
        logger.exception("Erro na ferramenta %s", name)
        result = {"error": "Não foi possível consultar essa informação."}
        ToolInvocation.objects.create(
            conversation=conversation, tool=name, arguments=args, result=result, error=str(exc)
        )
    return result


def basic_mode(conversation: Conversation, text: str) -> str:
    """Modo determinístico, sem modelo: apenas ferramentas e textos cadastrados."""
    normalized = (text or "").lower()
    config = AgentConfig.get_solo()

    if any(word in normalized for word in ("olá", "ola", "oi", "bom dia", "boa tarde")):
        return config.greeting
    if any(word in normalized for word in ("humano", "atendente", "pessoa", "transferir")):
        execute_tool(conversation, "handoff", {"reason": "Solicitação do cliente"})
        return "Claro, vou encaminhar você para uma atendente humana 🌷"
    if any(word in normalized for word in ("entrega", "retirada", "frete", "taxa")):
        info = execute_tool(conversation, "get_delivery_info", {})
        parts = []
        if info.get("pickup_available"):
            parts.append("Retirada disponível")
        if info.get("delivery_available"):
            fee = float(info.get("delivery_fee") or 0)
            parts.append(
                f"Entrega: {'grátis' if fee == 0 else f'R$ {fee:.2f}'.replace('.', ',')}"
            )
        return " | ".join(parts) + " (valores cadastrados no sistema)."
    if any(word in normalized for word in ("status", "pedido", "andamento")):
        return (
            "Posso consultar o status! Me informe o número do pedido e o telefone "
            "usado na encomenda."
        )
    if any(word in normalized for word in ("cardápio", "cardapio", "produto", "bolo", "preço", "preco")):
        products = execute_tool(conversation, "list_products", {})
        items = products.get("products", [])
        if not items:
            return "Ainda não há produtos cadastrados no cardápio."
        lines = [
            f"{p['name']} — R$ {float(p['price']):.2f}".replace(".", ",")
            for p in items[:8]
        ]
        return "Temos: " + "; ".join(lines) + ". Deseja detalhes de algum?"
    if any(word in normalized for word in ("categoria", "categorias")):
        cats = execute_tool(conversation, "list_categories", {})
        names = [c["name"] for c in cats.get("categories", [])]
        return "Categorias: " + ", ".join(names) if names else "Nenhuma categoria cadastrada."

    return (
        "Posso ajudar com o cardápio, preços, disponibilidade, entrega e status do pedido. "
        "O que você gostaria de saber?"
    )


def run_agent(conversation: Conversation, inbound_text: str) -> None:
    config = AgentConfig.get_solo()
    if not config.is_enabled or conversation.state != Conversation.STATE_BOT:
        return

    if not client.is_configured():
        return

    if not config.is_working_now():
        send_reply(conversation, config.away_message)
        return

    from apps.ai_lab import groq_client

    llm_available = groq_client.is_configured() or bool(settings.AI.get("API_KEY"))
    if config.ai_enabled and llm_available:
        try:
            message = _llm_message(conversation, inbound_text)
            if not message:
                return
            corrections = []
            for _round in range(3):
                calls = message.get("tool_calls") or []
                if not calls:
                    content = (message.get("content") or "").strip()
                    if content:
                        send_reply(conversation, content)
                        return
                    corrections.append({
                        "role": "user",
                        "content": "Sua resposta veio vazia. Responda em uma frase curta em português.",
                    })
                    message = _llm_message(conversation, inbound_text, corrections)
                    continue

                had_error = False
                for call in calls:
                    import json

                    function = call.get("function", {})
                    args = function.get("arguments", "{}")
                    try:
                        args = json.loads(args) if isinstance(args, str) else args
                    except ValueError:
                        args = {}
                    if not isinstance(args, dict):
                        args = {}
                    result = execute_tool(conversation, function.get("name", ""), args)
                    if isinstance(result, dict) and ("erro" in result or "error" in result):
                        had_error = True
                if had_error:
                    corrections.append({
                        "role": "user",
                        "content": (
                            "Uma ferramenta retornou erro. Corrija os argumentos usando "
                            "somente dados reais do sistema; se faltar informação, pergunte."
                        ),
                    })
                message = _llm_message(conversation, inbound_text, corrections)
            send_reply(conversation, config.fallback_message)
            return
        except (requests.RequestException, groq_client.GroqServiceError) as exc:
            logger.warning("Falha no modelo de linguagem: %s", type(exc).__name__)
            send_reply(conversation, config.fallback_message)
            return

    send_reply(conversation, basic_mode(conversation, inbound_text))
