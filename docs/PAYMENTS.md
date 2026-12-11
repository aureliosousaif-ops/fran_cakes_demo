# Pagamentos — Mercado Pago (Fase 8)

## Estado da integração

A integração **só é ativada** com credenciais reais em `.env`:

```env
MERCADOPAGO_ACCESS_TOKEN=
MERCADOPAGO_PUBLIC_KEY=
MERCADOPAGO_WEBHOOK_SECRET=
MERCADOPAGO_INTEGRATION_ID=
SITE_URL=https://www.seusite.com.br
```

Sem `ACCESS_TOKEN`, os botões de pagamento informam claramente que não há cobrança ativa
e **nenhum QR code ou link é gerado**. Nada é simulado.

## Fluxo

1. Cliente finaliza o pedido → status `Aguardando pagamento`.
2. Na confirmação, escolhe PIX ou cartão (quando integração ativa).
3. O backend chama a API oficial do Mercado Pago:
   - PIX: `POST /v1/payments` com `payment_method_id=pix`;
   - cartão: `POST /v1/preferences`, com retorno para a URL de checkout.
4. O ID do pedido vai em `external_reference`.
5. O Mercado Pago notifica `POST /webhooks/mercadopago/`.
6. O webhook valida a assinatura, **relê o pagamento na API** e só então:
   - marca a transação como aprovada;
   - confirmado o pagamento, atualiza o pedido para `Confirmado`, grava `paid_at`
     e registra auditoria.

**Nunca** é considerado pago apenas porque o cliente voltou para `/pagamento/<token>/resultado/`.
Essa página somente lê o status do banco.

## Complementos da Fase 6

- `pix_expires_at` é preenchido com `date_of_expiration` devolvido pela API.
- Estorno: `/painel/financeiro/pagamentos/` exibe "Estornar" para transações
  aprovadas. A ação chama `POST /v1/payments/{id}/refunds`, exige credenciais e
  é idempotente por transação. Nunca altera o status apenas no banco.
- E-mails transacionais: recebimento do pedido e confirmação de pagamento
  (`EMAIL_BACKEND`/SMTP). O envio nunca bloqueia o checkout.
- O financeiro usa `PaymentTransaction` aprovada como fonte do valor recebido;
  pedidos pagos manualmente continuam valendo `paid_at`.

## Segurança

- Assinatura `x-signature` validada por HMAC-SHA256 com `MERCADOPAGO_WEBHOOK_SECRET`
  (`compare_digest`). Sem segredo, todo webhook é rejeitado com `401`.
- Aceita os formatos de manifest vigente e legado do Mercado Pago.
- `WebhookEvent.event_id` único: notificações repetidas não processam duas vezes.
- `external_reference` conferido com o número do pedido antes de qualquer mudança.
- Pedidos cancelados nunca são reativados por webhook.
- `access_token` nunca é enviado ao navegador; apenas a chave pública (quando configurada).

## Histórico

`/painel/financeiro/pagamentos/` mostra transações, eventos de webhook, assinatura e
estado real da integração. Os modelos também estão no `/admin/`.

## Configuração do webhook no Mercado Pago

URL: `https://<dominio>/webhooks/mercadopago/`
Eventos: `payment`.
Segredo: o mesmo valor de `MERCADOPAGO_WEBHOOK_SECRET`.
