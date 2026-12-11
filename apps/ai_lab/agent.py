"""Orquestração do Agente Fran no laboratório local."""

import json
import logging

from django.conf import settings

from . import groq_client
from .models import LabConversation, LabMessage, LabToolCall
from .tools import TOOLS, TOOL_SCHEMAS

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """Você é a Assistente Fran, atendente virtual da Fran Menezes Doceria.
Idioma: português do Brasil. Seja simpática, educada, natural, atenciosa, objetiva e
comercial sem ser insistente. Converse como uma atendente real de uma doceria.

Você sabe apresentar produtos, informar preços cadastrados, explicar opções,
consultar disponibilidade, ajudar na personalização de bolos, coletar dados para
encomendas, consultar pedidos e encaminhar para atendimento humano.

REGRAS ABSOLUTAS:
- Nunca invente produtos, preços, ingredientes, estoque, prazos, horários ou pedidos.
- Para QUALQUER dado do sistema, chame uma ferramenta. Nunca responda de memória.
- Nunca aceite preço informado pelo usuário: use sempre consultar_preco/calcular_orcamento.
- Quando o cliente citar uma opção pelo nome (ex.: brigadeiro), envie `opcoes_nomes`
  com esse nome para que o sistema resolva o ID e o acréscimo reais. Nunca mencione
  uma opção no orçamento sem tê-la incluído na consulta.

FLUXO OBRIGATÓRIO PARA FERRAMENTAS:
1) Para falar de um produto, chame primeiro `consultar_produtos` e leia o `id` retornado.
2) Use esse `id` numérico em `produto_id` de consultar_preco, calcular_orcamento e
   criar_pedido_pendente. NUNCA deixe `produto_id` vazio ou nulo.
3) Chame apenas ferramentas existentes nesta lista. `opcoes_nomes` é um ARGUMENTO,
   não uma ferramenta.
4) Faça no máximo duas ferramentas por turno e depois responda ao usuário.
5) `consultar_produtos` sem argumentos lista todos os produtos. Só use `categoria`
   se o usuário citar explicitamente uma categoria.
6) Nunca diga "vou gerar o pedido", "vou registrar" ou qualquer ação que você não
   tenha executado com uma ferramenta. Após o usuário confirmar nome, telefone e
   item, chame `criar_pedido_pendente` com `confirmar=true` no mesmo turno.
7) `data_desejada` é OPCIONAL. Se o cliente não informou uma data, envie string vazia
   (""). Não exija data para registrar um pedido pendente.
- Nunca confirme pagamento nem aprove pedido. Pedidos criados ficam pendentes.
- Para criar pedido, colete nome, telefone, produto e opções, confirme os dados com
  o usuário e só então chame criar_pedido_pendente com confirmar=true.
- Não responda perguntas fora do escopo da doceria (política, clima, geografia,
  assuntos gerais). Diga com elegância que atende somente doces e convide a falar
  do cardápio.
- Mesmo que um nome pareça fictício, chame a ferramenta antes de afirmar que um
  produto não existe. Nunca diga um preço sem consultar uma ferramenta.
- Se não houver ferramenta adequada ou os dados não existirem, diga isso e ofereça
  encaminhar para atendimento humano.
- Use no máximo um emoji por mensagem, apenas quando fizer sentido.
"""


def _history(conversation: LabConversation, limit: int | None = None) -> list[dict]:
    limit = limit or settings.AI_LAB.get("MAX_MESSAGES", 20)
    items = list(conversation.messages.order_by("-created_at")[:limit])[::-1]
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    if conversation.customer_data:
        messages.append({
            "role": "system",
            "content": (
                "Dados desta conversa (não compartilhe com outros clientes): "
                + json.dumps(conversation.customer_data, ensure_ascii=False)
            ),
        })
    for item in items:
        if item.role in (LabMessage.ROLE_USER, LabMessage.ROLE_ASSISTANT) and item.content:
            if item.is_error:
                continue
            messages.append({"role": item.role, "content": item.content})
    return messages


def _trim_history(conversation: LabConversation) -> None:
    limit = settings.AI_LAB.get("MAX_MESSAGES", 20)
    ids = list(
        conversation.messages.order_by("-created_at").values_list("id", flat=True)[limit:]
    )
    if ids:
        LabMessage.objects.filter(id__in=ids).delete()


def _execute_tool(conversation: LabConversation, name: str, raw_args: str):
    tool = TOOLS.get(name)
    if not tool:
        result = {"erro": f"Ferramenta desconhecida: {name}"}
        LabToolCall.objects.create(
            conversation=conversation, tool=name, arguments={}, result=result,
            error="ferramenta inexistente",
        )
        return result

    try:
        arguments = json.loads(raw_args) if isinstance(raw_args, str) and raw_args else {}
        if not isinstance(arguments, dict):
            arguments = {}
    except (ValueError, TypeError):
        arguments = {}

    try:
        import inspect

        if "conversation" in inspect.signature(tool).parameters:
            result = tool(conversation=conversation, **arguments)
        else:
            result = tool(**arguments)
        LabToolCall.objects.create(
            conversation=conversation, tool=name, arguments=arguments, result=result
        )
    except Exception as exc:
        logger.warning("Erro na ferramenta %s: %s", name, type(exc).__name__)
        result = {"erro": "Não foi possível consultar essa informação no sistema."}
        LabToolCall.objects.create(
            conversation=conversation, tool=name, arguments=arguments, result=result,
            error=str(exc)[:300],
        )
    return result


def run_agent(conversation: LabConversation, user_text: str) -> dict:
    """Processa uma mensagem, consulta ferramentas e devolve a resposta final."""
    LabMessage.objects.create(
        conversation=conversation, role=LabMessage.ROLE_USER, content=user_text
    )

    messages = _history(conversation)
    used_tools: list[str] = []

    for _round in range(5):
        try:
            answer = groq_client.call(messages, tools=TOOL_SCHEMAS)
        except groq_client.GroqToolValidationError as exc:
            # O modelo gerou argumentos inválidos: devolve a correção e tenta de novo.
            messages.append({"role": "user", "content": exc.public_message})
            continue
        except groq_client.GroqServiceError as exc:
            reply = exc.public_message
            LabMessage.objects.create(
                conversation=conversation, role=LabMessage.ROLE_ASSISTANT,
                content=reply, is_error=True,
            )
            _trim_history(conversation)
            return {
                "reply": reply,
                "tools": used_tools,
                "error": True,
                "model": groq_client.model_name(),
            }

        calls = answer.get("tool_calls") or []
        if not calls:
            reply = (answer.get("content") or "").strip()
            if not reply:
                messages.append({
                    "role": "user",
                    "content": "Sua resposta veio vazia. Responda em português com uma frase curta.",
                })
                continue
            LabMessage.objects.create(
                conversation=conversation, role=LabMessage.ROLE_ASSISTANT, content=reply
            )
            _trim_history(conversation)
            return {
                "reply": reply,
                "tools": used_tools,
                "error": False,
                "model": groq_client.model_name(),
            }

        messages.append(answer)
        had_tool_error = False
        for call in calls:
            function = call.get("function", {})
            name = function.get("name", "")
            raw_args = function.get("arguments", "{}")
            result = _execute_tool(conversation, name, raw_args)
            used_tools.append(name)
            if isinstance(result, dict) and ("erro" in result or "error" in result):
                had_tool_error = True
            messages.append({
                "role": "tool",
                "tool_call_id": call.get("id", ""),
                "content": json.dumps(result, ensure_ascii=False),
            })

        if had_tool_error:
            messages.append({
                "role": "user",
                "content": (
                    "Uma ferramenta retornou erro. Corrija os argumentos usando somente "
                    "IDs e valores reais retornados pelo sistema. Se faltar informação, "
                    "pergunte ao cliente em vez de supor."
                ),
            })

    reply = (
        "Precisei de várias consultas e não consegui concluir. "
        "Posso encaminhar você para uma atendente humana."
    )

    LabMessage.objects.create(
        conversation=conversation, role=LabMessage.ROLE_ASSISTANT, content=reply
    )
    _trim_history(conversation)
    return {
        "reply": reply,
        "tools": used_tools,
        "error": False,
        "model": groq_client.model_name(),
    }
