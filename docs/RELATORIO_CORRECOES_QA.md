# Relatório de correções QA — Etapa 2

Referência: `docs/RELATORIO_TESTES_COMPLETOS.md`.  
Backup prévio: `backups/fran-20261123-005807.sqlite3.gz` e snapshot `backups/qa_correcoes_antes_20261123.zip`.  
Nenhuma funcionalidade foi removida; nenhum dado foi apagado; nenhum pagamento ou mensagem real foi executado.

---

## C-1 — Envenenamento do webhook Mercado Pago

- **Causa raiz:** `process_webhook` verificava idempotência e criava `WebhookEvent` **antes** da validação HMAC, usando chave derivada de `topic:data_id:action`.
- **Arquivos:** `apps/payments/services.py`, `apps/payments/tests.py`.
- **Solução:** HMAC validada primeiro; notificação inválida retorna 401 sem gravar evento; `event_id` passa a ser o ID real da notificação; idempotência preservada após validação.
- **Testes:** `apps.payments` → **14/14 OK**, incluindo `test_invalid_signature_is_rejected_without_poisoning_event_id` e `test_legitimate_notification_after_invalid_one_is_processed`.
- **Resultado:** corrigido.

## C-2 — XSS persistido em `LegalPage.content`

- **Causa raiz:** template usava `|safe` diretamente em conteúdo editável.
- **Arquivos:** `templates/website/legal.html`, `apps/core/templatetags/fran_filters.py`, `requirements.txt` (`bleach`), `apps/website/tests.py`.
- **Solução:** filtro `legal_html` sanitiza com whitelist de tags/atributos/protocolos; `<script>`, `onerror` e `javascript:` removidos; formatação legítima preservada.
- **Testes:** `apps.website` → **17/17 OK**, com casos malicioso e legítimo.
- **Resultado:** corrigido.

## C-3 — WhatsApp não usava Groq sem `AI_API_KEY`

- **Causa raiz:** `run_agent` exigia `settings.AI["API_KEY"]` para entrar no modo IA.
- **Arquivos:** `apps/whatsapp/agent.py`, `apps/whatsapp/tests.py`.
- **Solução:** modo IA habilitado quando `groq_client.is_configured()` **ou** `AI_API_KEY` existe; erros `GroqServiceError` tratados; fallback preservado.
- **Testes:** `apps.whatsapp` → **27/27 OK**, incluindo `test_agent_uses_groq_without_second_api_key`.
- **Resultado:** corrigido com mocks; envio real depende de credenciais Meta.

## C-4 — Lucro realizado com estorno duplicado

- **Causa raiz:** `paid_sales_total` já excluía estornos e `build_report` subtraía `refunds` novamente; estornos parciais eram tratados como integrais.
- **Arquivos:** `apps/payments/models.py` + migração `0002`, `apps/payments/services.py`, `apps/finance/services.py`, `apps/payments/tests.py`, `apps/finance/tests.py`.
- **Solução:** `refunded_amount` e `refund_references`; estorno parcial mantém status aprovado e ajusta recebível; estorno integral libera estoque, cancela recebível e limpa `paid_at`; `realized_profit` não desconta duas vezes; idempotência por referência.
- **Testes:** `apps.payments` + `apps.finance` → **26/26 OK**, incluindo estorno parcial, integral, repetido e `test_full_refund_does_not_double_count_realized_profit`.
- **Resultado:** corrigido.

## I-1 — Cupom AJAX com `ok: true` em falha

- **Causa raiz:** `_json_cart(cart)` sobrescrevia `"ok": False`.
- **Arquivos:** `apps/orders/views.py`, `apps/orders/tests.py`.
- **Solução:** mesclação invertida — `{**_json_cart(cart), "ok": ok, "message": message}`.
- **Testes:** `apps.orders` → **37/37 OK**, com `test_invalid_coupon_returns_ok_false`.
- **Resultado:** corrigido.

## I-2 — Mensagem de estoque invisível no checkout

- **Causa raiz:** mensagens do Django não eram renderizadas no template público base.
- **Arquivos:** `templates/base.html`, `apps/orders/tests.py`.
- **Solução:** bloco `messages` com `role="status"` e `aria-live="polite"`.
- **Testes:** `apps.orders` → **38/38 OK**, com `test_stock_error_is_visible_on_cart_page`.
- **Resultado:** corrigido.

## I-3 — Custo ausente no histórico de estoque

- **Arquivos:** `templates/admin_panel/stock_movements.html`, `apps/admin_panel/tests.py`.
- **Solução:** coluna "Custo unit." com `unit_cost|brl`; histórico existente preservado.
- **Testes:** `apps.admin_panel` → **41/41 OK**, com `test_history_shows_unit_cost`.
- **Resultado:** corrigido.

## I-4 — Rate limit de login burlado por `X-Forwarded-For`

- **Causa raiz:** IP do cliente era lido de cabeçalho controlável.
- **Arquivos:** `apps/accounts/views.py`, `config/settings/base.py`, `apps/core/tests_security.py`.
- **Solução:** `TRUST_X_FORWARDED_FOR` (padrão `False`) e `TRUSTED_PROXY_IPS`; sem proxy confiável, usa `REMOTE_ADDR`.
- **Testes:** `apps.core` + `apps.accounts` → **49/49 OK**, com `test_forwarded_for_header_cannot_reset_attempts`.
- **Resultado:** corrigido.

## I-5 — Allowlist ignorada em `nova/` e `limpar/`

- **Arquivos:** `apps/ai_lab/views.py`, `apps/ai_lab/tests.py`.
- **Solução:** `_allowed()` aplicado nas duas rotas (403/redirect).
- **Testes:** `apps.ai_lab` → **25/25 OK**, com `test_allowlist_blocks_new_and_clear`.
- **Resultado:** corrigido.

## I-6 — CSS compilado desatualizado

- **Arquivos:** `static/src/input.css`, `tailwind.config.js`, `static/dist/app.css`, `apps/core/tests_security.py`.
- **Solução:** novo build com `npm run build:css`; regra `grid-template-columns:2fr 1fr 2fr auto` presente.
- **Testes:** `apps.core` → **28/28 OK**, com `test_recipe_form_grid_rule_is_compiled`; Playwright confirmou 4 colunas.
- **Resultado:** corrigido.

## I-7 — Contraste AA

- **Arquivos:** `static/src/input.css`, `tailwind.config.js`, `static/dist/app.css`, `apps/core/tests_security.py`.
- **Solução:** tokens `--brand-rose-aa` (#9A4F63) e `--brand-rose-aa-hover` (#8F4A5C) aplicados a `.eyebrow`, `.btn-primary` e hover; identidade rosa preservada.
- **Testes:** `apps.core` → **28/28 OK**; Playwright mediu **5,48:1** para botão e eyebrow (≥4,5:1).
- **Resultado:** corrigido.

## I-8 — Robustez com argumentos inválidos

- **Arquivos:** `apps/ai_lab/agent.py`, `apps/whatsapp/agent.py`, `apps/ai_lab/tests.py`, `apps/whatsapp/tests.py`.
- **Solução:** erros das ferramentas devolvidos ao modelo com pedido de correção; argumentos não-dict normalizados; respostas vazias solicitam nova resposta; registros de ferramentas continuam auditados sem expor segredos.
- **Testes:** `apps.ai_lab` + `apps.whatsapp` → **54/54 OK**, com `test_agent_recovers_from_tool_error` e `test_agent_recovers_from_invalid_tool_call`.
- **Resultado:** corrigido em ambiente simulado.

---

## Validação final

| Comando | Resultado |
|---|---|
| `python manage.py test --settings=config.settings.testing` | **269/269 OK** |
| `python manage.py check` | OK |
| `python manage.py check --settings=config.settings.production` | OK |
| `python manage.py makemigrations --check --dry-run` | Sem mudanças |
| `PRAGMA integrity_check` (banco real, somente leitura) | `ok` |
| Migrations aplicadas | 64 |
| Playwright 1440/768/390 px | 0 overflow, 0 page errors |
| Contraste medido no navegador | 5,48:1 |

## Dependências de credenciais externas

Mercado Pago (`ACCESS_TOKEN`, `PUBLIC_KEY`, `WEBHOOK_SECRET`), WhatsApp Meta (`ACCESS_TOKEN`, `PHONE_NUMBER_ID`, `APP_SECRET`, `WEBHOOK_VERIFY_TOKEN`), SMTP. O modelo Groq já está configurado no `.env`; as chamadas ao vivo foram feitas somente no laboratório, sem dados reais de clientes.

## Riscos que permanecem

- Integrações de pagamento e WhatsApp **não foram validadas com credenciais reais** — webhooks e envios foram simulados.
- O modelo Groq é não determinístico; a robustez foi testada com mocks, mas a redação final pode variar.
- Não há CI configurada; nada impede uma regressão futura se os testes não forem executados no pipeline.
- Deploy em VPS, HTTPS real, monitoramento e 2FA não foram executados.

**Conclusão:** os 12 problemas do QA estão corrigidos e testados. O projeto **ainda não está pronto para produção** por depender de credenciais reais e validação em ambiente externo.
