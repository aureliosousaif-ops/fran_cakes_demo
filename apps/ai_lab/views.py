"""Views do Laboratório do Agente IA (somente equipe autorizada)."""

import json
import time

from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.admin_panel.decorators import painel_required
from apps.core.audit import log_action
from apps.core.models import AuditLog

from . import groq_client
from .agent import run_agent
from .models import LabConversation, LabMessage


def _allowed(request):
    allowed = settings.AI_LAB.get("ALLOWED_USERS") or []
    if not allowed:
        return True
    return request.user.email.lower() in [str(u).lower() for u in allowed]


def _rate_limit_key(request):
    return f"ai_lab:rate:{request.user.pk}:{int(time.time()) // 60}"


def _rate_limited(request):
    limit = settings.AI_LAB.get("RATE_PER_MINUTE", 20)
    key = _rate_limit_key(request)
    current = cache.get(key, 0)
    if current >= limit:
        return True
    cache.set(key, current + 1, 60)
    return False


@painel_required
def laboratorio(request):
    if not _allowed(request):
        messages.error(request, "Seu usuário não está autorizado a usar o laboratório.")
        return redirect("admin_panel:dashboard")

    conversation = (
        LabConversation.objects.filter(user=request.user).first()
        or LabConversation.objects.create(user=request.user)
    )
    requested = request.GET.get("conversa", "").strip()
    if requested:
        other = LabConversation.objects.filter(user=request.user, pk=requested).first()
        if other:
            conversation = other

    return render(request, "admin_panel/agent_lab.html", {
        "conversation": conversation,
        "conversations": LabConversation.objects.filter(user=request.user)[:12],
        "messages": conversation.messages.all(),
        "model": groq_client.model_name(),
        "configured": groq_client.is_configured(),
        "max_chars": settings.AI_LAB.get("MAX_INPUT_CHARS", 1000),
    })


@painel_required
@require_POST
def laboratorio_enviar(request):
    if not _allowed(request):
        return JsonResponse({"error": "Usuário não autorizado."}, status=403)

    try:
        data = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"error": "Mensagem inválida."}, status=400)

    text = str(data.get("mensagem", "")).strip()
    max_chars = settings.AI_LAB.get("MAX_INPUT_CHARS", 1000)
    if not text:
        return JsonResponse({"error": "Escreva uma mensagem."}, status=400)
    if len(text) > max_chars:
        return JsonResponse(
            {"error": f"A mensagem deve ter no máximo {max_chars} caracteres."}, status=400
        )
    if any(ord(ch) < 32 and ch not in "\n\t" for ch in text):
        return JsonResponse({"error": "Mensagem contém caracteres inválidos."}, status=400)

    if _rate_limited(request):
        return JsonResponse(
            {"error": "Muitas mensagens em pouco tempo. Aguarde um minuto."}, status=429
        )

    conversation_id = data.get("conversa")
    conversation = LabConversation.objects.filter(user=request.user).first()
    if conversation_id:
        conversation = LabConversation.objects.filter(
            user=request.user, pk=conversation_id
        ).first() or conversation
    if not conversation:
        conversation = LabConversation.objects.create(user=request.user)

    result = run_agent(conversation, text)
    log_action(request, AuditLog.ACTION_OTHER, conversation, {"agent": "lab_message"})
    return JsonResponse({**result, "conversa": str(conversation.pk)})


@painel_required
@require_POST
def laboratorio_nova(request):
    if not _allowed(request):
        messages.error(request, "Seu usuário não está autorizado a usar o laboratório.")
        return redirect("admin_panel:dashboard")
    conversation = LabConversation.objects.create(user=request.user)
    log_action(request, AuditLog.ACTION_CREATE, conversation)
    return redirect(f"{reverse('admin_panel:laboratorio')}?conversa={conversation.pk}")


@painel_required
@require_POST
def laboratorio_limpar(request, pk):
    if not _allowed(request):
        return JsonResponse({"error": "Usuário não autorizado."}, status=403)
    conversation = LabConversation.objects.filter(user=request.user, pk=pk).first()
    if not conversation:
        return JsonResponse({"error": "Conversa não encontrada."}, status=404)
    LabMessage.objects.filter(conversation=conversation).delete()
    log_action(request, AuditLog.ACTION_OTHER, conversation, {"agent": "lab_clear"})
    return JsonResponse({"ok": True})
