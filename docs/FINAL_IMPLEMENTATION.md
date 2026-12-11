# Implementação final — comparação com a auditoria

Backup prévio: `backups/fran-20261122-225411.sqlite3.gz`. Nenhuma migration destrutiva.

## Prioridade 1 — Estoque

| Pendência | Implementação | Validação |
|---|---|---|
| Telas de entrada/saída/perda | `StockMovementForm` + `/painel/estoque/movimentacoes/nova/`, `stock_movement_create`, motivo/quantidade/custo/data | `StockMovementPanelTests` (2 testes) |
| Registro de data | `StockMovement.date` + migração `inventory/0003` | `test_adjust_stock_records_date_and_cost` |
| Estoque negativo no banco | `MinValueValidator` + 2 `CheckConstraint` | `test_database_rejects_negative_quantity` |
| Baixa automática em todos os canais | `apps/orders/status_service.py::transition_order` usado pelo painel, webhook e marcação de pago; reserva→consumo→liberação | `WebhookStockTests`, `UnifiedTransitionTests` |
| Validação antes da confirmação | `stock_shortages_for_product()` no checkout, IA e WhatsApp; `reserve_order` valida novamente | `test_stock_shortages_for_product` |
| Reversão em cancelamento/estorno | `release_order` no cancelamento, estorno e reembolso; `paid_at` limpado no refund | `test_cancel_after_confirmation_releases_reservation`, `test_refund_calls_provider_and_is_idempotent` |

## Prioridade 2 — Receitas e precificação

| Pendência | Implementação | Validação |
|---|---|---|
| Administrar receitas no painel | `RecipeForm` + formset de `RecipeIngredient`, rotas `recipe_form`/`recipe_form_edit` | `RecipePanelTests.test_recipe_form_saves_ingredients` |
| Ingredientes/quantidades | formset com `ingredient`, `quantity`, `notes` | custo 18,00 / unidade 1,80 no teste |
| Custo unitário, mão de obra, embalagem | já existentes (`cost_per_unit`, `labor_cost`, `packaging_cost`) e exibidos no formulário | testes de custo |
| Margem configurável | `AppSetting.pricing_margin_percent` (padrão 30) | `test_suggested_price_uses_cost_and_configured_margin` |
| Preço sugerido | `catalog/pricing_suggestion.py`, exibido no formulário do produto | custo 10 × 1,5 = 15,00 |
| Preço manual preservado | `AppSetting.pricing_manual_price_allowed`; nada sobrescreve `Product.price` automaticamente | leitura de código + teste |
| Histórico de custo/preço | `PriceHistory` + `Product.save()` registrando old/new/cost/margin | `test_suggested_price...` (segunda parte) |

## Prioridade 3 — Financeiro

| Pendência | Implementação | Validação |
|---|---|---|
| Lucro realizado | `build_report()['realized_profit']` = recebido − custo consumido (movimentações) − despesas pagas − estornos; novo bloco no DRE | `RealizedProfitTests` (100,00 apurados) |
| Recebíveis automáticos | `_ensure_receivable()` chamado na transição para Confirmado | `test_confirmation_reserves_and_creates_receivable`, `WebhookStockTests` |
| Estornos e reconciliação | refund limpa `paid_at`, cancela recebível, libera estoque; ledger inclui estorno | testes de pagamento existentes + código |
| Despesas de compra | checkbox "Gerar despesa" no formulário de entrada de estoque | `test_entry_creates_movement_and_expense` |
| Relatórios com dados de teste | dados criados nos testes de financeiro/pagamentos/estoque | 10 testes de financeiro |

## Prioridade 4 — IA e WhatsApp

| Pendência | Implementação | Validação |
|---|---|---|
| Modelo padrão alinhado | `GROQ_MODEL` padrão e `.env.example` = `openai/gpt-oss-120b` (modelo que respondeu ao vivo) | leitura de config |
| WhatsApp usa Groq | `whatsapp/agent.py::_llm_message` usa `ai_lab.groq_client` quando `GROQ_API_KEY` existe; mantém fallback `AI_*` | leitura de código |
| Aliases corrigidos | `erro`→`error` em `calcular_orcamento`; `inspect.signature` injeta `conversation` em ambos os agentes | `ExpandedAliasDispatchTests` (3) |
| Confirmação explícita | `criar_pedido_pendente` exige `confirmar=true`; prompt do WhatsApp reforça uso exclusivo | `test_pending_order_requires_confirmation` |
| Contexto do cliente | `customer_data` usado no prompt do laboratório; `coletar_dados_cliente` grava por conversa; WhatsApp usa `Conversation.customer` | `CustomerContextTests` |
| Não inventar dados | ferramentas continuam lendo ORM; validação de estoque adicionada | testes de preço/estoque |

## Prioridade 5 — Pedidos e produção

| Pendência | Implementação | Validação |
|---|---|---|
| Máquina de estados unificada | `apps/orders/status_service.py`; `admin_panel/services.py` reexporta para compatibilidade | `UnifiedTransitionTests` |
| Webhook corrigido | confirma via `transition_order` (reserva + tarefas + recebível) | `WebhookStockTests` |
| Integração confirmação/estoque/produção/financeiro | efeitos centralizados na transição | `StockIntegrationTests`, `WebhookStockTests` |
| Notificações de status | `send_status_notification()` + `templates/email/order_status.txt`, chamado na transição | `test_status_change_notifies_customer` |
| Recebíveis nos eventos corretos | criação na confirmação; cancelamento no estorno | testes acima |

## Prioridade 6 — Painel e segurança

| Pendência | Implementação | Validação |
|---|---|---|
| RBAC produtos/categorias | rotas adicionadas ao `PROTECTED_VIEWS` com view/add/change/delete | 40 testes do painel |
| Leitura vs escrita | escrita de OtherIncome e Customer passou a exigir `add/change/delete` | `RolesAndPermissionsTests` |
| Webhooks com falha controlada | `_api()` no `process_webhook` captura `RequestException`, registra evento e responde 502 | leitura de código (sem teste de rede real) |
| Docs inconsistentes | README, DEPLOY (`$scheme`), SETUP, PERFORMANCE e `imagens_loja/README` corrigidos | `grep` de verificação |

## Prioridade 7 — Visual

| Pendência | Implementação | Validação |
|---|---|---|
| Logo/favicon oficiais | extraídos de `logo.mhtml` sem redesenho: `logo-oficial.webp`, `logo-mono-oficial.webp`, `favicon-oficial.png`; templates atualizados | inspeção visual + testes da suíte |
| OG image | placeholder substituído por `logo-oficial.webp` (produto mantém imagem real quando existe) | leitura de template |
| Fotos reais nos produtos | `import_store_photos` copia 23 WebP para `media/produtos/` e associa automaticamente quando há produto com nome compatível (hoje 0 produtos — nada inventado) | comando executado |
| Resíduos | 5 WebP órfãos e 76 GIFs 1×1 removidos **após** confirmar ausência de referências em templates/JS/CSS e no banco | script de verificação prévia |
| Intro contínua | animação SVG/GSAP não foi modificada; apenas a imagem do monograma na cena da marca | testes de intro preservados |

## Validação final executada

- `python manage.py test --settings=config.settings.testing` → **254/254 OK**
- `python manage.py check` → sem issues
- `python manage.py makemigrations --check --dry-run` → sem mudanças pendentes
- `python manage.py check --settings=config.settings.production` → sem issues (com variáveis de teste)
- Backup criado antes das mudanças e preservado

## Itens que seguem dependendo de credenciais/dados externos

- Mercado Pago, WhatsApp Cloud API e SMTP (credenciais reais).
- Cadastro de produtos/ingredientes/receitas/pedidos com dados reais da doceria.
- Deploy em VPS (não executado, conforme solicitado).
