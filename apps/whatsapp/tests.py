"""Testes do agente de WhatsApp (ferramentas controladas e webhook)."""

import hashlib
import hmac
import json
from datetime import time
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase, override_settings

from apps.catalog.models import Category, OptionGroup, OptionValue, Product
from apps.orders.models import Order

from .agent import basic_mode, execute_tool, run_agent
from .client import WhatsAppNotConfigured
from .models import AgentConfig, Conversation, HandoffRecord, Message, ToolInvocation
from .tools import TOOLS, criar_pedido_pendente, solicitar_atendimento_humano
from .tools import calculate_price, create_order, get_order_status, list_products
from .webhook import verify_signature

WA_SETTINGS = {
    "ACCESS_TOKEN": "TEST-WA-TOKEN",
    "PHONE_NUMBER_ID": "123456789",
    "BUSINESS_ACCOUNT_ID": "",
    "WEBHOOK_VERIFY_TOKEN": "verify-me",
    "APP_SECRET": "wa-secret",
}


class WhatsAppBase(TestCase):
    def setUp(self):
        self.config = AgentConfig.get_solo()
        self.config.is_enabled = True
        self.config.working_hours_start = time(0, 0)
        self.config.working_hours_end = time(23, 59, 59)
        self.config.working_days = []
        self.config.save()
        self.conversation = Conversation.objects.create(
            phone="5511999999999", contact_name="Ana"
        )
        self.category = Category.objects.create(name="Bolos teste WA", slug="bolos-teste-wa")
        self.product = Product.objects.create(
            name="Bolo WA", slug="bolo-wa", category=self.category,
            price=Decimal("100.00"), is_available=True,
        )
        self.group = OptionGroup.objects.create(name="Recheio WA", slug="recheio-wa")
        self.value = OptionValue.objects.create(
            group=self.group, name="Brigadeiro", price_delta=Decimal("20.00")
        )
        self.product.option_groups.add(self.group)


class ToolTests(WhatsAppBase):
    def test_list_products_uses_database(self):
        result = list_products("bolos-teste-wa")
        self.assertEqual(result["found"], 1)
        self.assertEqual(result["products"][0]["name"], "Bolo WA")

    def test_calculate_price_uses_catalog_values(self):
        result = calculate_price(self.product.pk, [self.value.pk], 2)
        self.assertEqual(result["unit_price"], "120.00")
        self.assertEqual(result["total"], "240.00")

    def test_calculate_price_rejects_foreign_option(self):
        other_group = OptionGroup.objects.create(name="Outro", slug="outro-wa")
        other = OptionValue.objects.create(group=other_group, name="Outro valor", price_delta=Decimal("999"))
        result = calculate_price(self.product.pk, [other.pk])
        self.assertIn("error", result)

    def test_create_order_has_whatsapp_source(self):
        result = create_order(
            self.conversation, "Ana", "11999999999", self.product.pk,
            [self.value.pk], 1, delivery_mode="pickup",
        )
        self.assertIn("number", result)
        order = Order.objects.get(number=result["number"])
        self.assertEqual(order.source, Order.SOURCE_WHATSAPP)
        self.assertEqual(order.whatsapp_conversation, self.conversation)
        self.assertEqual(order.total, Decimal("120.00"))
        self.assertEqual(order.status, Order.STATUS_AWAITING_PAYMENT)

    def test_create_order_rejects_unavailable_product(self):
        self.product.is_available = False
        self.product.save(update_fields=["is_available"])
        result = create_order(self.conversation, "Ana", "11999999999", self.product.pk)
        self.assertIn("error", result)
        self.assertFalse(Order.objects.exists())

    def test_get_order_status_requires_matching_phone(self):
        result = create_order(
            self.conversation, "Ana", "11999999999", self.product.pk, [self.value.pk]
        )
        reference = result["number"]
        self.assertIn("status", get_order_status(reference, "11999999999"))
        self.assertIn("error", get_order_status(reference, "11888888888"))

    def test_execute_tool_is_audited(self):
        execute_tool(self.conversation, "list_categories", {})
        self.assertEqual(ToolInvocation.objects.filter(tool="list_categories").count(), 1)
        execute_tool(self.conversation, "inexistente", {})
        self.assertEqual(ToolInvocation.objects.filter(tool="inexistente").count(), 1)


class AgentTests(WhatsAppBase):
    @patch("apps.whatsapp.agent.client.is_configured", return_value=True)
    @patch("apps.whatsapp.agent.send_reply")
    def test_agent_disabled_does_not_reply(self, mock_reply, _configured):
        self.config.is_enabled = False
        self.config.save()
        run_agent(self.conversation, "olá")
        mock_reply.assert_not_called()

    @patch("apps.whatsapp.agent.client.is_configured", return_value=True)
    @patch("apps.whatsapp.agent.send_reply")
    def test_basic_mode_uses_configured_greeting(self, mock_reply, _configured):
        run_agent(self.conversation, "olá")
        mock_reply.assert_called_once_with(self.conversation, self.config.greeting)

    @patch("apps.whatsapp.agent.client.is_configured", return_value=True)
    @patch("apps.whatsapp.agent.send_reply")
    def test_basic_mode_lists_real_products(self, mock_reply, _configured):
        run_agent(self.conversation, "cardápio")
        text = mock_reply.call_args[0][1]
        self.assertIn("Bolo WA", text)
        self.assertIn("100,00", text)

    @patch("apps.whatsapp.agent.client.is_configured", return_value=True)
    @patch("apps.whatsapp.agent.send_reply")
    def test_handoff_switches_conversation_to_human(self, mock_reply, _configured):
        run_agent(self.conversation, "quero falar com atendente")
        self.conversation.refresh_from_db()
        self.assertEqual(self.conversation.state, Conversation.STATE_HUMAN)

    @patch("apps.whatsapp.agent.client.is_configured", return_value=True)
    @patch("apps.whatsapp.agent.send_reply")
    @patch("apps.whatsapp.agent._llm_message")
    def test_llm_tool_calls_are_executed(self, mock_llm, mock_reply, _configured):
        self.config.ai_enabled = True
        self.config.save()
        mock_llm.side_effect = [
            {
                "tool_calls": [{
                    "function": {"name": "list_products", "arguments": json.dumps({})}
                }]
            },
            {"content": "Encontrei um bolo no cardápio!"},
        ]
        with override_settings(AI={"API_KEY": "test-key", "MODEL": "test", "BASE_URL": ""}):
            run_agent(self.conversation, "o que vocês têm?")
        self.assertTrue(ToolInvocation.objects.filter(tool="list_products").exists())
        mock_reply.assert_called_once()


@override_settings(WHATSAPP=WA_SETTINGS)
class WebhookTests(WhatsAppBase):
    def signature(self, body: bytes) -> str:
        digest = hmac.new(WA_SETTINGS["APP_SECRET"].encode(), body, hashlib.sha256).hexdigest()
        return f"sha256={digest}"

    def test_verification_challenge(self):
        response = self.client.get(
            "/webhooks/whatsapp/",
            {"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "abc123"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"abc123")

    def test_bad_verification_token(self):
        response = self.client.get(
            "/webhooks/whatsapp/",
            {"hub.mode": "subscribe", "hub.verify_token": "errado", "hub.challenge": "abc"},
        )
        self.assertEqual(response.status_code, 403)

    def test_invalid_signature(self):
        payload = json.dumps({"entry": []}).encode()
        response = self.client.post(
            "/webhooks/whatsapp/", payload, content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256="sha256=invalida",
        )
        self.assertEqual(response.status_code, 401)

    @patch("apps.whatsapp.webhook.run_agent")
    def test_inbound_message_creates_conversation_and_message(self, mock_agent):
        payload = json.dumps({
            "entry": [{
                "changes": [{
                    "value": {
                        "messages": [{
                            "id": "wamid-1", "from": "5511888888888", "type": "text",
                            "text": {"body": "Olá"}, "timestamp": "1700000000",
                        }],
                        "contacts": [{"profile": {"name": "Bia"}}],
                    }
                }]
            }]
        }).encode()
        response = self.client.post(
            "/webhooks/whatsapp/", payload, content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256=self.signature(payload),
        )
        self.assertEqual(response.status_code, 200)
        conversation = Conversation.objects.get(phone="5511888888888")
        self.assertEqual(conversation.contact_name, "Bia")
        self.assertTrue(Message.objects.filter(message_id="wamid-1").exists())
        mock_agent.assert_called_once()

    def test_signature_helper(self):
        body = b'{"a":1}'
        self.assertFalse(verify_signature(body, ""))
        self.assertTrue(verify_signature(body, self.signature(body)))


class ExpandedPlanTests(WhatsAppBase):
    def test_all_required_tool_names_are_exposed(self):
        for name in [
            "consultar_produtos", "consultar_preco", "verificar_disponibilidade",
            "consultar_agenda", "calcular_orcamento", "criar_pedido_pendente",
            "consultar_status_pedido", "solicitar_atendimento_humano",
        ]:
            self.assertIn(name, TOOLS, name)

    def test_pending_order_requires_confirmation(self):
        result = criar_pedido_pendente(
            self.conversation, "Ana", "11999999999", self.product.pk,
            [self.value.pk], confirmar=False,
        )
        self.assertIn("erro", result)
        self.assertFalse(Order.objects.exists())

        result = criar_pedido_pendente(
            self.conversation, "Ana", "11999999999", self.product.pk,
            [self.value.pk], confirmar=True,
        )
        self.assertIn("number", result)
        self.assertEqual(Order.objects.get().status, Order.STATUS_AWAITING_PAYMENT)

    def test_handoff_creates_structured_record(self):
        solicitar_atendimento_humano(self.conversation, "cliente solicitou")
        record = HandoffRecord.objects.get(conversation=self.conversation)
        self.assertEqual(record.to_state, Conversation.STATE_HUMAN)
        self.assertIn("cliente solicitou", record.reason)

    def test_closed_dates_block_agent(self):
        config = AgentConfig.get_solo()
        from django.utils import timezone

        config.closed_dates = [timezone.localdate().isoformat()]
        config.save(update_fields=["closed_dates"])
        self.assertFalse(config.is_working_now())


class ExpandedAliasDispatchTests(WhatsAppBase):
    def test_portuguese_alias_receives_conversation(self):
        from .agent import execute_tool

        result = execute_tool(self.conversation, "criar_pedido_pendente", {
            "customer_name": "Ana", "phone": "11999999999",
            "product_id": self.product.pk, "confirmar": False,
        })
        self.assertIn("erro", result)
        self.assertTrue(ToolInvocation.objects.filter(tool="criar_pedido_pendente").exists())

    def test_handoff_alias_creates_record(self):
        from .agent import execute_tool

        execute_tool(self.conversation, "solicitar_atendimento_humano", {"motivo": "teste"})
        self.assertTrue(HandoffRecord.objects.filter(conversation=self.conversation).exists())

    def test_budget_alias_returns_error_for_unknown_product(self):
        from .tools import calcular_orcamento

        result = calcular_orcamento(999999)
        self.assertIn("erro", result)


class InvalidToolArgumentsTests(WhatsAppBase):
    @override_settings(
        AI={"API_KEY": "", "MODEL": "", "BASE_URL": ""},
        GROQ={"API_KEY": "fake", "MODEL": "teste", "TIMEOUT": 5, "MAX_TOKENS": 300},
    )
    def test_agent_recovers_from_invalid_tool_call(self):
        config = AgentConfig.get_solo()
        config.is_enabled = True
        config.ai_enabled = True
        config.working_hours_start = time(0, 0)
        config.working_hours_end = time(23, 59, 59)
        config.working_days = []
        config.save()

        invalid = {
            "id": "c1", "type": "function",
            "function": {"name": "consultar_preco", "arguments": '{"produto_id": 999999}'},
        }
        with patch("apps.ai_lab.groq_client.call", side_effect=[
            {"role": "assistant", "content": "", "tool_calls": [invalid]},
            {"role": "assistant", "content": "Não achei esse produto.", "tool_calls": []},
        ]) as llm, patch("apps.whatsapp.agent.send_reply") as reply:
            with patch("apps.whatsapp.agent.client.is_configured", return_value=True):
                run_agent(self.conversation, "preço?")

        self.assertEqual(llm.call_count, 2)
        reply.assert_called_once()
        self.assertIn("Não achei", reply.call_args[0][1])


class GroqOnlyModeTests(WhatsAppBase):
    @override_settings(
        AI={"API_KEY": "", "MODEL": "", "BASE_URL": ""},
        GROQ={"API_KEY": "fake-groq-key", "MODEL": "modelo-teste",
              "TIMEOUT": 5, "MAX_TOKENS": 300},
    )
    def test_agent_uses_groq_without_second_api_key(self):
        config = AgentConfig.get_solo()
        config.is_enabled = True
        config.ai_enabled = True
        config.working_hours_start = time(0, 0)
        config.working_hours_end = time(23, 59, 59)
        config.working_days = []
        config.save()

        with patch("apps.ai_lab.groq_client.call", return_value={
            "role": "assistant", "content": "Olá da Groq", "tool_calls": []
        }) as llm, patch("apps.whatsapp.agent.send_reply") as reply:
            with patch("apps.whatsapp.agent.client.is_configured", return_value=True):
                run_agent(self.conversation, "olá")

        self.assertEqual(llm.call_count, 1)
        reply.assert_called_once()
        self.assertEqual(reply.call_args[0][1], "Olá da Groq")


class PanelTests(WhatsAppBase):
    def setUp(self):
        super().setUp()
        from apps.core.models import User

        staff = User.objects.create_superuser(
            email="wa@example.com", password="senha-segura-123", name="WA"
        )
        self.client.force_login(staff)

    def test_panel_pages(self):
        for url in [
            "/painel/whatsapp/",
            "/painel/whatsapp/conversas/",
            f"/painel/whatsapp/conversas/{self.conversation.pk}/",
            "/painel/whatsapp/configuracao/",
        ]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_takeover_pause_resume(self):
        self.client.post(f"/painel/whatsapp/conversas/{self.conversation.pk}/assumir/")
        self.conversation.refresh_from_db()
        self.assertEqual(self.conversation.state, Conversation.STATE_HUMAN)
        self.client.post(f"/painel/whatsapp/conversas/{self.conversation.pk}/pausar/")
        self.conversation.refresh_from_db()
        self.assertEqual(self.conversation.state, Conversation.STATE_PAUSED)
        self.client.post(f"/painel/whatsapp/conversas/{self.conversation.pk}/retomar/")
        self.conversation.refresh_from_db()
        self.assertEqual(self.conversation.state, Conversation.STATE_BOT)
