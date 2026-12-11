# Agente de WhatsApp IA (Fase 9)

## Estado

Integração **desativada** até que existam credenciais da WhatsApp Business Cloud API:

```env
WHATSAPP_ACCESS_TOKEN=
WHATSAPP_PHONE_NUMBER_ID=
WHATSAPP_BUSINESS_ACCOUNT_ID=
WHATSAPP_WEBHOOK_VERIFY_TOKEN=
WHATSAPP_APP_SECRET=
AI_API_KEY=
AI_MODEL=gpt-4o-mini
AI_BASE_URL=
```

Mesmo com as credenciais, o agente só atende se `is_enabled` estiver marcado no
painel. Sem chave de modelo, ele opera em **modo básico** (palavras-chave consultando
as mesmas ferramentas) — sem inventar respostas.

## Webhook

- URL: `https://<dominio>/webhooks/whatsapp/`
- Verificação GET: `hub.mode=subscribe`, `hub.verify_token` = `WHATSAPP_WEBHOOK_VERIFY_TOKEN`.
- POST: assinatura `X-Hub-Signature-256` (ou `sha1`) validada com `WHATSAPP_APP_SECRET`.
- Mensagens repetidas são ignoradas pelo `message_id` único.

## Ferramentas controladas

O modelo **nunca** acessa o ORM. Ele escolhe apenas entre:

`list_categories`, `list_products`, `get_product`, `check_availability`,
`calculate_price`, `get_delivery_info`, `create_order`, `get_order_status`, `handoff`.

Cada chamada é registrada em `ToolInvocation` com argumentos e resultado. Preços são
recalculados no backend a partir de opções cadastradas; pedidos criados pelo agente
recebem `source=whatsapp` e ficam vinculados à conversa. Consulta de status exige o
telefone cadastrado no pedido.

## Atendimento humano

No painel `/painel/whatsapp/conversas/<id>/`:

- **Assumir**: conversa passa para `Humano` e é atribuída ao atendente.
- **Pausar**: agente automático parado.
- **Retomar**: volta ao modo bot.
- **Encerrar**: marca como encerrada.

O histórico de mensagens, ferramentas usadas e pedidos originados fica na mesma tela.

## Configuração

`/painel/whatsapp/configuracao/` permite editar personalidade, saudação, mensagem de
fora do horário, fallback, dias/horários de atendimento e ativação. Tudo é gravado no
banco (`AgentConfig`) e auditado.

## Produção

O processamento é feito na requisição do webhook, com timeout no provedor e no modelo.
Para alto volume, recomendado mover `run_agent` para fila (Celery/RQ) e responder `200`
ao Meta imediatamente.
