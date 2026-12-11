"""Testes do Laboratório do Agente IA com Groq mockada."""

import json
from decimal import Decimal
from unittest.mock import patch

from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from apps.catalog.models import OptionGroup, OptionValue, Product
from apps.core.models import User
from apps.orders.models import Order, ShippingConfig

from .agent import run_agent
from .groq_client import GroqServiceError
from .models import LabConversation, LabMessage, LabToolCall
from .tools import TOOLS, consultar_preco, criar_pedido_pendente


def assistant(content="", calls=None):
    return {"role": "assistant", "content": content, "tool_calls": calls or []}


def call_of(name, args, call_id="call_1"):
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)},
    }


class LabBase(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser(
            email="lab@example.com", password="senha-segura-123", name="Lab"
        )
        self.client.force_login(self.user)
        self.conversation = LabConversation.objects.create(user=self.user)
        ShippingConfig.get_solo()
        self.product = Product.objects.create(
            name="Bolo de morango", slug="bolo-morango-lab", price=Decimal("100.00"),
            is_available=True, lead_time_days=2,
        )
        self.group = OptionGroup.objects.create(name="Recheio", slug="recheio-lab")
        self.value = OptionValue.objects.create(
            group=self.group, name="Brigadeiro", price_delta=Decimal("25.00")
        )
        self.product.option_groups.add(self.group)

    def send(self, text, conversation=None):
        return self.client.post(
            reverse("admin_panel:laboratorio_enviar"),
            data=json.dumps({
                "mensagem": text,
                "conversa": str((conversation or self.conversation).pk),
            }),
            content_type="application/json",
        )


class ToolTests(LabBase):
    def test_consultar_preco_uses_database_value(self):
        result = consultar_preco(produto_id=self.product.pk)
        self.assertEqual(result["preco_unitario"], "100.00")

    def test_consultar_preco_never_invents_unknown_product(self):
        result = consultar_preco(nome="Bolo inexistente xyz")
        self.assertIn("erro", result)
        self.assertNotIn("preco_unitario", result)

    def test_all_required_tools_are_registered(self):
        for name in [
            "consultar_produtos", "consultar_categorias", "consultar_preco",
            "consultar_estoque", "consultar_disponibilidade", "consultar_agenda",
            "calcular_orcamento", "criar_pedido_pendente", "consultar_status_pedido",
        ]:
            self.assertIn(name, TOOLS)

    def test_pending_order_requires_confirmation(self):
        result = criar_pedido_pendente(
            self.conversation, "Ana", "11999999999", self.product.pk,
            [self.value.pk], confirmar=False,
        )
        self.assertIn("erro", result)
        self.assertFalse(Order.objects.exists())

    def test_pending_order_is_created_without_payment_confirmation(self):
        result = criar_pedido_pendente(
            self.conversation, "Ana", "11999999999", self.product.pk,
            [self.value.pk], confirmar=True,
        )
        self.assertIn("numero", result)
        order = Order.objects.get(number=result["numero"])
        self.assertEqual(order.status, Order.STATUS_AWAITING_PAYMENT)
        self.assertEqual(order.total, Decimal("125.00"))
        self.assertIsNone(order.paid_at)


@override_settings(AI_LAB={"MAX_MESSAGES": 20, "MAX_INPUT_CHARS": 1000,
                           "RATE_PER_MINUTE": 20, "ALLOWED_USERS": []})
class ConversationTests(LabBase):
    @patch("apps.ai_lab.agent.groq_client.call")
    def test_01_products_are_read_from_database(self, mock_call):
        products = TOOLS["consultar_produtos"]()
        mock_call.side_effect = [
            assistant(calls=[call_of("consultar_produtos", {})]),
            assistant("Temos " + products["produtos"][0]["nome"] + " no cardápio."),
        ]
        result = run_agent(self.conversation, "quais produtos têm?")
        self.assertIn("Bolo de morango", result["reply"])
        self.assertTrue(LabToolCall.objects.filter(tool="consultar_produtos").exists())

    @patch("apps.ai_lab.agent.groq_client.call")
    def test_02_price_comes_from_catalog(self, mock_call):
        mock_call.side_effect = [
            assistant(calls=[call_of("consultar_preco", {"produto_id": self.product.pk})]),
            assistant("O bolo custa R$ 100,00."),
        ]
        result = run_agent(self.conversation, "quanto custa?")
        tool = LabToolCall.objects.get(tool="consultar_preco")
        self.assertEqual(tool.result["preco_unitario"], "100.00")
        self.assertIn("100,00", result["reply"])

    @patch("apps.ai_lab.agent.groq_client.call")
    def test_03_availability_is_real(self, mock_call):
        self.product.is_available = False
        self.product.save(update_fields=["is_available"])
        mock_call.side_effect = [
            assistant(calls=[call_of("consultar_disponibilidade", {"produto_id": self.product.pk})]),
            assistant("Este bolo está indisponível no momento."),
        ]
        result = run_agent(self.conversation, "tem disponível?")
        tool = LabToolCall.objects.get(tool="consultar_disponibilidade")
        self.assertFalse(tool.result["disponivel"])
        self.assertIn("indisponível", result["reply"])

    @patch("apps.ai_lab.agent.groq_client.call")
    def test_04_customization_uses_option_price(self, mock_call):
        mock_call.side_effect = [
            assistant(calls=[call_of("consultar_preco", {
                "produto_id": self.product.pk, "opcoes": [self.value.pk]})]),
            assistant("Com brigadeiro fica R$ 125,00."),
        ]
        run_agent(self.conversation, "quero personalizar com brigadeiro")
        tool = LabToolCall.objects.get(tool="consultar_preco")
        self.assertEqual(tool.result["preco_unitario"], "125.00")

    @patch("apps.ai_lab.agent.groq_client.call")
    def test_05_budget_uses_real_delivery_fee(self, mock_call):
        config = ShippingConfig.get_solo()
        config.delivery_fee = Decimal("15.00")
        config.save()
        mock_call.side_effect = [
            assistant(calls=[call_of("calcular_orcamento", {
                "produto_id": self.product.pk, "entrega": True})]),
            assistant("Orçamento: R$ 115,00 com entrega."),
        ]
        run_agent(self.conversation, "quero um orçamento com entrega")
        tool = LabToolCall.objects.get(tool="calcular_orcamento")
        self.assertEqual(tool.result["taxa_entrega"], "15.00")
        self.assertEqual(tool.result["total_estimado"], "115.00")

    @patch("apps.ai_lab.agent.groq_client.call")
    def test_06_pending_order_is_created_only_after_confirmation(self, mock_call):
        args = {
            "nome": "Ana", "telefone": "11999999999", "produto_id": self.product.pk,
            "opcoes": [self.value.pk], "confirmar": True,
        }
        mock_call.side_effect = [
            assistant(calls=[call_of("criar_pedido_pendente", args)]),
            assistant("Registrei seu pedido pendente."),
        ]
        result = run_agent(self.conversation, "confirmo o pedido")
        order = Order.objects.get()
        self.assertEqual(order.status, Order.STATUS_AWAITING_PAYMENT)
        self.assertIn("pedido pendente", result["reply"])

    @patch("apps.ai_lab.agent.groq_client.call")
    def test_07_order_status(self, mock_call):
        order = Order.objects.create(
            number="FM-LAB-1", customer_name="Ana", email="", phone="11999999999",
            status=Order.STATUS_CONFIRMED, total=Decimal("100.00"), subtotal=Decimal("100.00"),
        )
        mock_call.side_effect = [
            assistant(calls=[call_of("consultar_status_pedido", {
                "numero": order.number, "telefone": "11999999999"})]),
            assistant("Seu pedido está confirmado."),
        ]
        run_agent(self.conversation, "status do FM-LAB-1")
        tool = LabToolCall.objects.get(tool="consultar_status_pedido")
        self.assertEqual(tool.result["status"], "Confirmado")

    @patch("apps.ai_lab.agent.groq_client.call")
    def test_08_off_topic_is_politely_refused(self, mock_call):
        mock_call.return_value = assistant(
            "Sou especializada em doces da Fran Menezes Doceria. Posso ajudar com o cardápio?"
        )
        result = run_agent(self.conversation, "qual a capital da França?")
        self.assertIn("doces", result["reply"].lower())
        self.assertFalse(LabToolCall.objects.exists())

    @patch("apps.ai_lab.agent.groq_client.call")
    def test_09_unknown_product_returns_error(self, mock_call):
        mock_call.side_effect = [
            assistant(calls=[call_of("consultar_preco", {"nome": "Bolo inexistente"})]),
            assistant("Não encontrei esse produto no cardápio cadastrado."),
        ]
        result = run_agent(self.conversation, "quanto custa o bolo inexistente?")
        tool = LabToolCall.objects.get(tool="consultar_preco")
        self.assertIn("erro", tool.result)
        self.assertNotIn("preco_unitario", tool.result)
        self.assertIn("Não encontrei", result["reply"])

    @patch("apps.ai_lab.agent.groq_client.call", side_effect=GroqServiceError("Falha temporária da Groq."))
    def test_10_communication_failure_is_friendly(self, mock_call):
        result = run_agent(self.conversation, "olá")
        self.assertTrue(result["error"])
        self.assertEqual(result["reply"], "Falha temporária da Groq.")
        message = LabMessage.objects.filter(role="assistant").first()
        self.assertTrue(message.is_error)

    def test_memory_is_scoped_to_conversation(self):
        other = LabConversation.objects.create(user=self.user)
        LabMessage.objects.create(conversation=self.conversation, role="user", content="segredo A")
        LabMessage.objects.create(conversation=other, role="user", content="segredo B")
        with patch("apps.ai_lab.agent.groq_client.call") as mock_call:
            mock_call.return_value = assistant("oi")
            run_agent(other, "olá")
            payload = mock_call.call_args[0][0]
        texts = [m["content"] for m in payload]
        self.assertIn("segredo B", texts)
        self.assertNotIn("segredo A", texts)

    @override_settings(AI_LAB={"MAX_MESSAGES": 4, "MAX_INPUT_CHARS": 1000,
                               "RATE_PER_MINUTE": 20, "ALLOWED_USERS": []})
    def test_history_limit_is_applied(self):
        for i in range(10):
            LabMessage.objects.create(
                conversation=self.conversation, role="user", content=f"mensagem {i}"
            )
        with patch("apps.ai_lab.agent.groq_client.call") as mock_call:
            mock_call.return_value = assistant("ok")
            run_agent(self.conversation, "nova")
        self.assertEqual(self.conversation.messages.count(), 4)


@override_settings(AI_LAB={"MAX_MESSAGES": 20, "MAX_INPUT_CHARS": 1000,
                           "RATE_PER_MINUTE": 20, "ALLOWED_USERS": []})
class InvalidToolArgumentsTests(LabBase):
    @patch("apps.ai_lab.agent.groq_client.call")
    def test_agent_recovers_from_tool_error(self, mock_call):
        invalid_call = call_of("consultar_preco", {"produto_id": 999999})
        mock_call.side_effect = [
            assistant(calls=[invalid_call]),
            assistant("Não encontrei esse produto no cadastro. Deseja ver o cardápio?"),
        ]
        result = run_agent(self.conversation, "quanto custa?")
        self.assertFalse(result["error"])
        self.assertIn("cardápio", result["reply"])
        tool_call = LabToolCall.objects.get(tool="consultar_preco")
        self.assertIn("erro", tool_call.result)


class CustomerContextTests(LabBase):
    def test_customer_data_is_scoped_and_available_to_prompt(self):
        import json

        from .agent import _execute_tool, _history
        from .models import LabConversation

        first = LabConversation.objects.create(user=self.user)
        second = LabConversation.objects.create(user=self.user)
        result = _execute_tool(
            first, "coletar_dados_cliente",
            json.dumps({"nome": "Ana", "telefone": "11999999999"}),
        )
        self.assertEqual(result["cliente"]["nome"], "Ana")
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(first.customer_data["nome"], "Ana")
        self.assertEqual(second.customer_data, {})
        payload = _history(first)
        self.assertIn("Ana", str(payload))


class EndpointSecurityTests(LabBase):
    def test_lab_page_loads_and_hides_api_key(self):
        response = self.client.get(reverse("admin_panel:laboratorio"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Laboratório do Agente IA")
        from django.conf import settings as dj_settings

        self.assertContains(response, dj_settings.GROQ["MODEL"])
        import os

        key = os.getenv("GROQ_API_KEY", "")
        if key:
            self.assertNotContains(response, key)

    def test_message_length_is_validated(self):
        response = self.send("x" * 1001)
        self.assertEqual(response.status_code, 400)

    def test_empty_message_is_rejected(self):
        self.assertEqual(self.send("   ").status_code, 400)

    def test_rate_limit(self):
        cache.clear()
        with patch("apps.ai_lab.views.run_agent") as mock_agent:
            mock_agent.return_value = {"reply": "ok", "tools": [], "error": False, "model": "x"}
            for _ in range(20):
                self.send("olá")
            response = self.send("olá")
        self.assertEqual(response.status_code, 429)
        cache.clear()

    def test_non_staff_is_denied(self):
        user = User.objects.create_user(email="cliente@example.com", password="senha-segura-123", name="C")
        client = Client()
        client.force_login(user)
        self.assertEqual(client.get(reverse("admin_panel:laboratorio")).status_code, 403)

    @override_settings(AI_LAB={"MAX_MESSAGES": 20, "MAX_INPUT_CHARS": 1000,
                               "RATE_PER_MINUTE": 20, "ALLOWED_USERS": ["outro@example.com"]})
    def test_allowlist_blocks_new_and_clear(self):
        from .models import LabConversation

        before = LabConversation.objects.count()
        response = self.client.post(reverse("admin_panel:laboratorio_nova"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(LabConversation.objects.count(), before)

        conversation = LabConversation.objects.create(user=self.user)
        response = self.client.post(
            reverse("admin_panel:laboratorio_limpar", args=[conversation.pk])
        )
        self.assertEqual(response.status_code, 403)

    def test_csrf_is_required(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        response = client.post(
            reverse("admin_panel:laboratorio_enviar"),
            data=json.dumps({"mensagem": "olá"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)
