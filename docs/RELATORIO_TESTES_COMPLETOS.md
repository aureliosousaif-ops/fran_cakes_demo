# Relatório completo de testes — Fran Menezes Doceria

**Data:** 23/11/2026  
**Escopo:** todo o projeto atual, com foco em comportamento real — não apenas presença de código.  
**Ambiente:** Django 5.2, SQLite em memória (`config.settings.testing`), dados 100% fictícios, servidor local na porta 8123 para Playwright.  
**Restrições respeitadas:** nenhuma funcionalidade foi alterada; nenhum dado foi apagado; nenhum pagamento, mensagem real ou e-mail real foi enviado; nenhuma chave/token foi exposto; backup existente preservado. Único arquivo escrito no projeto: este relatório.

---

## 1. Resumo numérico

| Métrica | Valor |
|---|---:|
| Testes automatizados executados | **254** |
| Testes automatizados aprovados | **254** |
| Verificações manuais/QAs executadas | **144** |
| Total de verificações (automáticas + QA) | **398** |
| Aprovadas | **385** |
| Reprovadas | **11** |
| Parciais | **1** |
| Não executadas | **1** |
| Taxa de aprovação sobre o total | **96,7%** |
| Taxa de aprovação sobre verificações concluídas | **99,7%** (385/386) |

Distribuição das 144 verificações de QA: loja/painel 48 (47 OK, 1 falha) · estoque/financeiro 21 (18 OK, 3 falhas) · IA/segurança 48 (41 OK, 5 falhas, 1 parcial, 1 não executada) · visual/infra 27 (25 OK, 2 falhas).

---

## 2. Classificação por funcionalidade

| Funcionalidade | Classificação | Base |
|---|---|---|
| Página inicial, intro contínua, navegação, legal, sitemap/robots | **APROVADA** | Playwright + testes Django |
| Catálogo, filtros, busca, paginação, página do produto | **APROVADA** | 5 cenários + navegador |
| Galeria/lightbox | **APROVADA** | Playwright: 28 itens, teclado, contador |
| Personalização de bolos e cálculo de preço | **APROVADA** | backend recalcula; preço forjado ignorado |
| Carrinho, cupons, frete | **PARCIAL** | 9/10; defeito no retorno AJAX de cupom inválido |
| Checkout, confirmação e rastreamento | **APROVADA** | 9/9 cenários |
| Login, logout, RBAC e painel | **APROVADA** | 17/17 cenários, papéis testados |
| CRUD de produtos/ingredientes/receitas/clientes | **APROVADA** | uploads válidos, formset `items` |
| Gestão de pedidos e transições | **APROVADA** | reserva/produção/reversão verificadas |
| Relatórios CSV/PDF e configurações | **APROVADA** | BOM, `%PDF`, singletons |
| Estoque (entrada/saída/perda/ajuste, negativo, idempotência) | **APROVADA** | constraint e serviço validados |
| Reserva → consumo → reversão | **APROVADA** | segunda chamada não duplica |
| Agenda de produção e capacidade | **APROVADA** | bloqueio, antecedência, tarefas |
| Checkout com estoque insuficiente | **PARCIAL** | bloqueio correto; mensagem não aparece no HTML |
| Histórico de movimentações | **PARCIAL** | custo unitário não exibido |
| Financeiro (vendas, despesas, custos, recebíveis, relatórios) | **APROVADA** | consistência ponta a ponta |
| Lucro realizado | **REPROVADA** | estorno descontado duas vezes |
| Laboratório IA com Groq real | **PARCIAL** | dados do banco confirmados; robustez de argumentos |
| WhatsApp (webhook, HMAC, idempotência) | **APROVADA** | somente mocks |
| WhatsApp usando Groq com apenas `GROQ_API_KEY` | **REPROVADA** | cai no modo básico |
| Mercado Pago (fluxos com mocks) | **APROVADA** | approve/pending/duplicate/refund |
| Webhook Mercado Pago (segurança) | **REPROVADA** | envenenamento por notificação inválida preliminar |
| Segurança (CSRF, SQLi, segredos, uploads, rastreamento) | **REPROVADA** | 4 falhas confirmadas |
| Playwright desktop/mobile/tablet, menu, intro, teclado, skeleton | **APROVADA** | console errors 0, 0 requests falhas |
| Contraste AA e CSS compilado | **REPROVADA** | 2 falhas |
| Infraestrutura, migrações, DB, backup, produção | **APROVADA** | 12/12 verificações |
| Envios reais de WhatsApp/pagamentos | **DEPENDE DE CREDENCIAIS** | não executados por restrição |

---

## 3. Erros críticos

### C-1 — Envenenamento do webhook do Mercado Pago (P1)
`apps/payments/services.py:267-286`: a checagem de idempotência ocorre **antes** da validação HMAC e usa chave derivada (`topic:data_id:action`). Uma notificação inválida cria `WebhookEvent` com `status=failed`; a notificação legítima posterior é tratada como duplicata, retorna 200 e **nunca relê o pagamento**, deixando o pedido pendente para sempre.
**Reproduzir:** POST `/webhooks/mercadopago/` com assinatura inválida e `data.id=123456`; depois POST legítimo com a mesma `data.id`. Resultado: segundo POST com `status=failed`, pedido não confirmado.
**Correção:** validar assinatura primeiro; usar o `id` real da notificação; gravar evento somente após validação; em caso de falha, não marcar como processado.

### C-2 — XSS persistido em conteúdo institucional (P1)
`templates/website/legal.html:14` renderiza `{{ page.content|safe }}`. Um administrador com permissão de edição pode injetar `<script>` na política de privacidade/termos.
**Reproduzir:** criar/editar `LegalPage` com `<script>...</script>` no conteúdo; abrir `/privacidade/`; script executado.
**Correção:** sanitizar HTML com whitelist (ex.: `bleach`) ou renderizar escapado.

### C-3 — WhatsApp não usa Groq no cenário real (P1)
`apps/whatsapp/agent.py:198` exige `settings.AI["API_KEY"]` para ativar o modo IA; com apenas `GROQ_API_KEY` (configuração atual do `.env`) o agente cai no modo básico por palavras-chave.
**Reproduzir:** com `GROQ_API_KEY` definida e `AI_API_KEY` vazia, enviar mensagem ao webhook; nenhuma chamada a `groq_client`.
**Correção:** habilitar caminho IA quando `groq_client.is_configured()` for verdadeiro, mantendo fallback.

### C-4 — Lucro realizado com estorno duplicado (P1)
`apps/finance/services.py:193` subtrai `refunds` embora `paid_sales_total()` já exclua transações estornadas e `refund_payment()` já limpe `paid_at`.
**Reproduzir:** pedido pago R$ 300, lucro realizado R$ 187,66; estornar; lucro cai para −R$ 412,34 (queda de R$ 600).
**Correção:** remover a subtração de `refunds` ou parar de excluir transações estornadas de `paid_sales_total()` — escolher uma única fonte de verdade.

---

## 4. Erros importantes

| ID | Erro | Reprodução | Correção recomendada |
|---|---|---|---|
| I-1 | AJAX de cupom devolve `"ok": true` mesmo em falha | `apps/orders/views.py`: `{"ok": ok, **_json_cart(cart)}` — `_json_cart` sobrescreve `ok` | mesclar `{**_json_cart(cart), "ok": ok, "message": message}` |
| I-2 | Erro de estoque insuficiente no checkout não aparece | forçar produto sem estoque e finalizar compra; mensagem criada mas `base.html`/`cart_detail.html` não renderizam `messages` | adicionar bloco de mensagens no template base público |
| I-3 | Custo unitário ausente no histórico de estoque | `/painel/estoque/movimentacoes/` — coluna não exibida | adicionar coluna `unit_cost` |
| I-4 | Rate limit de login burlado por `X-Forwarded-For` | 5 POSTs `/conta/entrar/` com IPs diferentes no header → nenhum bloqueio | usar `REMOTE_ADDR` ou `django-ipware` com trusted proxies |
| I-5 | Allowlist `AI_LAB_ALLOWED_USERS` ignorada em `nova/` e `limpar/` | usuário fora da lista: GET 302, POST enviar 403, mas `nova/` cria conversa e `limpar/` responde 200 | chamar `_allowed()` nas duas views |
| I-6 | CSS compilado desatualizado | `app.css` 670 regras vs rebuild 671; falta `.sm\:grid-cols-\[2fr_1fr_2fr_auto\]` usado em `recipe_form.html` | `npm run build:css` e versionar |
| I-7 | Contraste AA insuficiente | `.btn-primary` e `.eyebrow` = 2,90:1 (exigido 4,5:1) | escurecer rosa para texto/fundo ou ajustar tokens |
| I-8 | Robustez do agente IA | modelo gerou `modalidade` vazia; ferramenta errou e o agente não corrigiu; resposta final vazia caiu no fallback (`MAX_TOKENS=900`) | realimentar erro da ferramenta ao modelo; aumentar `GROQ_MAX_TOKENS` |

---

## 5. Problemas visuais e de acessibilidade

- Contraste 2,90:1 em `.btn-primary` (14px bold) e `.eyebrow` (12px), abaixo do mínimo AA 4,5:1.
- Formulário de ficha técnica cai para 1 coluna em telas ≥640px por classe ausente no CSS compilado.
- Demais verificações passaram: 74 templates sem imagens sem `alt`, `lang`, skip link, primeiro Tab foca o skip link, `aria-modal`, `prefers-reduced-motion`, 3 media queries, intro contínua em 3 viewports, menu mobile, lightbox e skeleton.
- Não foi medido contraste de todos os estados (hover/disabled/foco) nem contraste com imagens de fundo.

---

## 6. Problemas de segurança

1. XSS persistido em `LegalPage.content` (C-2).
2. Envenenamento do webhook MP (C-1).
3. Spoofing de IP no rate limit de login (I-4).
4. Bypass da allowlist do laboratório em duas rotas (I-5).
5. Observação: anônimo recebe 403 em vez de redirect de login porque `panel_permission_required` é o decorator mais externo — não é falha, mas piora UX.
6. `MAX_UPLOAD_MB` validado pela função validadora, não por upload real no navegador.

---

## 7. Integrações incompletas ou não validadas

| Integração | Situação |
|---|---|
| Mercado Pago (PIX/cartão/webhook/estorno) | Lógica aprovada com mocks; **depende de credenciais**; falha de segurança C-1 corrigir antes de ativar |
| WhatsApp Cloud API | Webhook/HMAC/idempotência aprovados com mocks; **depende de credenciais Meta**; falha C-3 corrigir antes de ativar |
| Groq laboratório | Real, chave no backend, valores do banco confirmados; limite ~8000 TPM e 429 tratado |
| WhatsApp + Groq | Requer correção C-3 |
| SMTP | Backend console em dev; e-mails de teste ficaram em `locmem` |
| Instagram via Meta API | Não implementado; cadastro manual |
| Deploy VPS/HTTPS real | Não executado (fora de escopo) |

---

## 8. Arquivos envolvidos nos achados

- `apps/payments/services.py` (C-1), `templates/website/legal.html` (C-2)
- `apps/whatsapp/agent.py` (C-3), `apps/finance/services.py` (C-4)
- `apps/orders/views.py` (I-1), `templates/base.html` / `templates/orders/cart_detail.html` (I-2)
- `templates/admin_panel/stock_movements.html` (I-3), `apps/accounts/views.py` (I-4)
- `apps/ai_lab/views.py` (I-5), `static/dist/app.css` / `static/src/input.css` (I-6, I-7)
- `apps/ai_lab/agent.py`, `apps/ai_lab/tools.py` (I-8)

---

## 9. Como reproduzir a bateria completa

```bash
cd C:\Users\kitiz\Documents\francakes
python manage.py test --settings=config.settings.testing
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py showmigrations
python manage.py collectstatic --dry-run --noinput
pip check
# Playwright (Chrome do sistema):
python manage.py runserver --settings=config.settings.development 8123
```

Scripts temporários ficaram em `C:\Users\kitiz\AppData\Local\Temp\opencode\qa_*`; screenshots em `C:\Users\kitiz\AppData\Local\Temp\qa_visual\`.

---

## 10. Observações finais

- Hash do `db.sqlite3` idêntico antes e depois: nenhum teste escreveu no banco real.
- `PRAGMA integrity_check` e `quick_check`: `ok`; 0 violações de FK; 63 migrations aplicadas; 70 tabelas.
- Backup `.gz` de 22/11 22:54 descompactado em ambiente isolado: `integrity_check=ok`, 61 migrations (snapshot anterior).
- 69 imagens em `media/`, 0 corrompidas; logo oficial e favicon válidos; resíduos confirmados como não utilizados antes da remoção anterior.
- Nenhuma correção foi aplicada nesta execução, conforme solicitado.

---

## 11. Atualização — Etapa 2 (correções)

Após a auditoria, **todos os 12 problemas (C-1..C-4, I-1..I-8) foram corrigidos e validados**. O detalhe está em `docs/RELATORIO_CORRECOES_QA.md`.

- Testes automatizados: **269/269 OK**
- `check`, `makemigrations --check`, `check --settings=production`: OK
- `PRAGMA integrity_check`: `ok`; 64 migrations aplicadas
- Playwright: contraste **5,48:1** em `.btn-primary` e `.eyebrow`; grid da ficha técnica com 4 colunas; 0 erros de página; 0 overflow em 1440/768/390 px
- Webhook MP, assinaturas, estornos e Groq/WhatsApp validados com mocks; nenhuma chamada real de pagamento/WhatsApp

**Pendências que permanecem:** credenciais reais de Mercado Pago e WhatsApp Meta, SMTP configurado, Instagram via API Meta, deploy em VPS. Portanto o projeto **não deve ser considerado pronto para produção** até essas integrações serem ativadas e validadas em ambiente real.
