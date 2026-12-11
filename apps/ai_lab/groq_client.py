"""Cliente oficial da Groq para o Laboratório do Agente IA.

A chave jamais sai do backend. Mensagens de erro são genéricas e a chave é
removida de qualquer texto antes de registrar logs.
"""

import logging
from typing import Any

from django.conf import settings

logger = logging.getLogger(__name__)


class GroqServiceError(Exception):
    """Erro amigável exibido no laboratório (sem detalhes sensíveis)."""

    def __init__(self, public_message: str):
        super().__init__(public_message)
        self.public_message = public_message


class GroqToolValidationError(GroqServiceError):
    """O modelo gerou argumentos inválidos para uma ferramenta."""


def _redact(text: str) -> str:
    key = settings.GROQ.get("API_KEY", "")
    return text.replace(key, "***") if key else text


def is_configured() -> bool:
    return bool(settings.GROQ.get("API_KEY"))


def model_name() -> str:
    return settings.GROQ.get("MODEL", "llama-3.3-70b-versatile")


def _tool_call_to_dict(call) -> dict:
    """Converte chamadas de ferramenta do SDK para dict serializável."""
    if isinstance(call, dict):
        function = call.get("function", {})
        return {
            "id": call.get("id", ""),
            "type": call.get("type", "function"),
            "function": {
                "name": function.get("name", ""),
                "arguments": function.get("arguments", "{}"),
            },
        }
    function = getattr(call, "function", None)
    return {
        "id": getattr(call, "id", ""),
        "type": getattr(call, "type", "function") or "function",
        "function": {
            "name": getattr(function, "name", "") if function else "",
            "arguments": getattr(function, "arguments", "{}") if function else "{}",
        },
    }


def _message_to_dict(message) -> dict[str, Any]:
    calls = getattr(message, "tool_calls", None) or []
    return {
        "role": "assistant",
        "content": getattr(message, "content", "") or "",
        "tool_calls": [_tool_call_to_dict(call) for call in calls],
    }


def call(messages: list[dict], tools: list[dict] | None = None,
         max_tokens: int | None = None) -> dict:
    """Chama o modelo e devolve a mensagem do assistente em formato dict."""
    if not is_configured():
        raise GroqServiceError("A chave da Groq não está configurada no servidor.")

    try:
        from groq import Groq

        client = Groq(
            api_key=settings.GROQ["API_KEY"],
            timeout=settings.GROQ.get("TIMEOUT", 30),
        )
        kwargs: dict[str, Any] = {
            "model": model_name(),
            "messages": messages,
            "max_tokens": max_tokens or settings.GROQ.get("MAX_TOKENS", 900),
            "temperature": 0.4,
        }
        if tools:
            # O Contrato da Groq exige {"type": "function", "function": {...}}
            kwargs["tools"] = [
                item if item.get("type") == "function"
                else {"type": "function", "function": item}
                for item in tools
            ]
            kwargs["tool_choice"] = "auto"

        response = client.chat.completions.create(**kwargs)
        return _message_to_dict(response.choices[0].message)
    except GroqServiceError:
        raise
    except Exception as exc:
        # Nunca registra a chave nem o corpo bruto da requisição.
        logger.warning("Falha Groq (%s): %s", type(exc).__name__, _redact(str(exc))[:300])
        if "tool call validation" in str(exc).lower() or "did not match schema" in str(exc).lower():
            raise GroqToolValidationError(
                "A última chamada de ferramenta teve argumentos inválidos. Corrija e tente novamente."
            )
        if type(exc).__name__ in {"APITimeoutError", "Timeout", "ReadTimeout"}:
            raise GroqServiceError(
                "A Groq demorou para responder. Tente novamente em instantes."
            )
        if type(exc).__name__ in {"AuthenticationError", "PermissionDeniedError"}:
            raise GroqServiceError(
                "Credencial da Groq inválida. Verifique GROQ_API_KEY no servidor."
            )
        if type(exc).__name__ in {"RateLimitError", "APIStatusError"}:
            raise GroqServiceError(
                "Limite ou indisponibilidade temporária da Groq. Aguarde e tente novamente."
            )
        raise GroqServiceError("Não foi possível consultar a Assistente Fran agora.")
