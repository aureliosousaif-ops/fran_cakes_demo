# Plano de expansão — Fran Menezes Doceria

Diagnóstico e planejamento da evolução do projeto existente para uma plataforma
completa de vendas, gestão, automação e inteligência artificial.

**Data do diagnóstico:** 22/11/2026
**Linha de base:** 147 testes passando (`python manage.py test`), `manage.py check` limpo.

## Progresso

- [x] **Fase 0 — Higiene e fundação**: README/ROADMAP atualizados, `.env.example`
  documentado (SMTP, `BACKUP_DIR`, `WHATSAPP_API_VERSION`), configuração de e-mail
  no `base.py`, `resolve_period` unificado em `apps.finance.services` e regra de
  preço centralizada em `catalog.options.price_for_option_ids` (usada pela API e
  pelo agente de IA).
- [x] **Fase 1 — Área do cliente, avaliações e LGPD**: app `apps.accounts` com
  cadastro/login/recuperação, perfil, endereços, pedidos, favoritos, pontos,
  consentimentos, exportação e anonimização; `ProductReview` com verificação de
  compra e moderação no painel; vínculo `Customer.user` no checkout.
- [x] **Fase 2 — Painel unificado e RBAC**: CRUDs no painel para ingredientes,
  fichas técnicas, dias/horários de produção, cupons, conteúdos (home,
  diferenciais, páginas legais, depoimentos, Instagram), entrega, parâmetros e
  configurações financeiras. Papéis (Proprietário, Administrador, Atendente,
  Produção, Financeiro) com permissões por modelo via `python manage.py setup_roles`.

- [x] **Fase 3 — Fidelidade e marketing**: pontos por compra elegível com
  idempotência e estorno em cancelamentos; hook no checkout, no pedido do agente
  de IA, na aprovação do pagamento e nas transições de status do painel;
  recompensas configuráveis com resgate controlado; cupom por cliente;
  público de marketing com consentimento e exportação CSV.

- [x] **Fase 4 — Estoque e produção refinados**: capacidade por horário e
  validação de antecedência/data bloqueada no checkout e no agendamento;
  alertas de estoque mínimo e validade no painel; ficha técnica com custo de mão
  de obra e embalagem (composição do custo por unidade).

- [x] **Fase 5 — Financeiro e conciliação**: `build_report` passou a conciliar
  `PaymentTransaction` aprovadas (valor da transação prevalece sobre `paid_at`);
  DRE de resultado estimado no painel; auditoria em contas pagas/recebidas;
  relatórios PDF/CSV com RBAC.
- [x] **Fase 6 — Ativação de pagamentos**: estrutura pronta para credenciais reais;
  `pix_expires_at` preenchido pela API; estorno solicitado à API oficial com
  idempotência; e-mails transacionais de pedido e pagamento aprovado; frete por
  CEP configurável por regras em `AppSetting`. Integrações continuam desativadas
  até credenciais reais — nada é simulado.

**Suíte atual:** 320 testes passando (`python manage.py test --settings=config.settings.testing`).

## Documentação complementar

- [`ACCOUNT.md`](ACCOUNT.md) — área do cliente, avaliações e LGPD.

## 1. Estado atual

O projeto **não é um projeto novo**. É uma base Django madura:

- 12 apps locais registrados, ~47 modelos, API DRF documentada (drf-spectacular).
- Site público com intro cinematográfica, catálogo, carrinho, checkout, pedidos,
  pagamentos, galeria de fotos reais, painel administrativo com 57 rotas.
- Webhooks assinados de Mercado Pago e WhatsApp, com idempotência e releitura
  da API do provedor.
- Serviços transacionais reutilizáveis em `inventory`, `production`, `finance`,
  `payments`, `whatsapp`, `catalog` e `orders`.
- 147 testes automatizados cobrindo as principais invariantes de negócio
  (preço calculado no backend, não duplicar baixa de estoque, não confirmar
  pagamento pelo navegador, HMAC inválido, LGPD, RBAC da API, etc.).

### Backup criado antes do planejamento

- `backups/fran-20261122-182820.sqlite3.gz` (banco)
- `backups/fran-completo-20261122-182921.zip` (código, templates, static, media, docs — 312 arquivos)

## 2. Matriz dos 17 módulos

| # | Módulo | Situação | Principal lacuna |
|---|---|---|---|
| 1 | Loja virtual | Implementada | Filtro por faixa de preço, mais vendidos/novidades, SEO por categoria |
| 2 | Personalizador | Base pronta (`OptionGroup`, `options.py`, `pricing.py`) | Regras de compatibilidade, upload de referência, preview, rascunho |
| 3 | Carrinho/checkout/pedidos | Implementado e transacional | Validação de data contra capacidade, área do cliente, e-mails |
| 4 | Pagamentos | Estrutura completa (PIX/cartão/HMAC/idempotência) | Credenciais, estorno, `pix_expires_at`, conciliação |
| 5 | Painel administrativo | 57 rotas, 30 templates | RBAC granular (hoje só `is_staff`) e CRUDs que hoje só existem no `/admin/` |
| 6 | Estoque/fichas técnicas | Modelos + serviços idempotentes | CRUDs no painel, alertas, validade, mão de obra/embalagem na ficha |
| 7 | Produção/agenda | `ProductionDay/Slot/Task` + API de slots | Capacidade por slot, responsável, calendário visual, consumer no checkout |
| 8 | Financeiro/relatórios | 7 modelos + `build_report` + PDF/CSV | Conciliação com `PaymentTransaction`, DRE, auditoria em baixas |
| 9 | IA/WhatsApp | Agente com 9 ferramentas, HMAC, painel | Credenciais, fila assíncrona (risco de timeout do webhook) |
| 10 | Fidelidade/marketing | `Coupon`, `accepts_marketing`, depoimentos | Programa de pontos (inexistente), newsletter, cupom por cliente |
| 11 | Avaliações | `Testimonial` editorial | Review transacional por pedido/produto com moderação |
| 12 | Configurações | `AppSetting`, BRAND via `.env`, singletons | Painel unificado, auditoria de `AppSetting`, tipos validados |
| 13 | Segurança/LGPD | CSRF, HMAC, CSP, auditoria, backup | Recuperação de senha, exportação/exclusão de dados, rate limit HTML, 2FA |
| 14 | Design/interações | Tokens, GSAP, lightbox, animações, responsivo | Skeleton loaders, design system documentado, estados vazios |
| 15 | Área do cliente | **Praticamente inexistente** | App de portal: login, perfil, pedidos, favoritos, pontos, LGPD |
| 16 | Infraestrutura | Settings por ambiente, WhiteNoise, deploy documentado | Deploy real, Postgres, Redis, fila, CI, monitoramento |
| 17 | Testes | 147 testes | CI/cobertura, testes dos novos módulos, correção README (138 → 147) |

## 3. Dependências externas (credenciais)

Nenhuma integração deve ser simulada como real. As seguintes precisam de
configuração e/ou decisão da proprietária:

- **Mercado Pago:** `MERCADOPAGO_ACCESS_TOKEN`, `MERCADOPAGO_PUBLIC_KEY`,
  `MERCADOPAGO_WEBHOOK_SECRET`, `MERCADOPAGO_INTEGRATION_ID`, webhook HTTPS público.
- **WhatsApp Business Platform:** `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`,
  `WHATSAPP_BUSINESS_ACCOUNT_ID`, `WHATSAPP_WEBHOOK_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET`.
- **IA:** `AI_PROVIDER`, `AI_MODEL`, `AI_API_KEY`, `AI_BASE_URL`.
- **Infra:** `SECRET_KEY`, `DATABASE_URL` (Postgres), `ALLOWED_HOSTS`, `SITE_URL`,
  `REDIS_URL`, `BACKUP_DIR`, domínio/DNS, certificado TLS, VPS.
- **E-mail transacional (novo):** configurar `EMAIL_BACKEND`/SMTP no `.env.example`.
- **Dados da marca:** textos institucionais reais, logo original, fotos, horários,
  endereço, política de cancelamento e termos — nunca inventar.

Chaves lidas pelo código mas ausentes no `.env.example`: `BACKUP_DIR`,
`WHATSAPP_API_VERSION`.

## 4. Riscos e regras de preservação

1. `Product` é o núcleo compartilhado por carrinho, checkout, receitas, produção,
   API e ferramentas da IA. Alterações de campo exigem testes de todos esses pontos.
2. A regra de preço hoje está replicada em `catalog/options.py`, `orders/api_views.py`
   e `whatsapp/tools.py` — centralizar antes de adicionar novas regras.
3. `create_order_from_cart` e `inventory.services` usam transações + `reference`
   única. Nunca reescrever a baixa de estoque; estender.
4. A transição de pedido para `Confirmado` dispara reserva/estoque/produção na
   mesma transação — qualquer novo efeito precisa ser idempotente.
5. `painel_required` usa `is_staff` e protege 26 testes: cliente autenticado não
   pode ganhar acesso ao painel.
6. `Testimonial.is_demo` deve continuar sinalizado; `integrations.*` do context
   processor deve continuar refletindo o estado real das integrações.
7. Singletons usam `pk=1` (`ShippingConfig`, `FinanceSettings`, `AgentConfig`) —
   nunca excluir.
8. CSS compilado é versionado: toda mudança visual exige `npm run build:css`.
9. CSP bloqueia scripts inline: todo JS novo vai em arquivo estático.
10. SQLite em desenvolvimento não exercita `select_for_update`; concorrência real
    exige Postgres.

## 5. Fases de implementação

### Fase 0 — Higiene e fundação
- Corrigir README/ROADMAP (138 → 147 testes; plano de 17 módulos).
- Documentar `BACKUP_DIR`, `WHATSAPP_API_VERSION` e SMTP no `.env.example`.
- Unificar `resolve_period` (duplicado em `metrics.py` e `finance/services.py`).
- Extrair regra de preço comum para `catalog/options.py` e usar nos 3 caminhos.
- **Testes:** suíte atual (147) + check + makemigrations --check.

### Fase 1 — Área do cliente e LGPD (módulos 15, 11, 13)
- App `apps.accounts` reaproveitando `core.User`.
- Cadastro/login/logout/recuperação de senha (depende de SMTP).
- Perfil, endereços, histórico e acompanhamento de pedidos por `customer`/token.
- Favoritos, pontos (estrutura), consentimentos LGPD, exportação/exclusão de dados.
- `Review` transacional (nota 1–5, comentário, imagem opcional, produto/pedido,
  verificação de compra, moderação).
- **Testes:** isolamento entre clientes, acesso ao painel negado, LGPD, review.

### Fase 2 — Painel unificado e RBAC (módulos 5, 12)
- Trazer para `/painel/` os CRUDs hoje só no `/admin/`: ingredientes, receitas,
  slots, cupons, `ShippingConfig`, `FinanceSettings`, conteúdos, depoimentos.
- Papéis com `groups`/`user_permissions` (Proprietário, Administrador, Atendente,
  Produção, Financeiro) sem alterar `painel_required`.
- Painel de configurações com auditoria em `AppSetting`.
- **Testes:** permissões por papel e auditoria.

### Fase 3 — Fidelidade e marketing (módulo 10)
- `LoyaltyAccount`/`LoyaltyTransaction`, regras de pontos sem duplicidade.
- Cupom por cliente, newsletter respeitando `accepts_marketing`.
- Pontuação dentro de `create_order_from_cart` **e** `whatsapp/tools.create_order`.
- **Testes:** pontos não duplicados, cupom inválido/expirado, consentimento.

### Fase 4 — Estoque e produção refinados (módulos 6, 7)
- CRUDs no painel; alertas de estoque mínimo; validade; ficha técnica ampliada.
- Capacidade por `ProductionSlot` em `create_tasks_for_order`.
- Consumo de `AvailableSlotsView` no checkout antes de confirmar.
- **Testes:** reserva/consumo/reversão idempotentes, capacidade, estoque negativo.

### Fase 5 — Financeiro e conciliação (módulo 8)
- `build_report` passa a considerar `PaymentTransaction` conciliado.
- DRE/resultado estimado (manter a redação "estimado, não lucro"), custo por pedido.
- Auditoria em `finance_account_pay/receive`; relatórios PDF/CSV com RBAC.
- **Testes:** pedido pendente nunca contado como recebido; relatórios com dados reais.

### Fase 6 — Ativação de pagamentos (módulos 4, 3)
- Credenciais reais em ambiente de staging; testar PIX/cartão/retorno/webhook.
- Estorno, preenchimento de `pix_expires_at`, e-mails de pedido, frete por CEP.
- **Testes:** HMAC, idempotência, releitura da API, recusa e reembolso.

### Fase 7 — IA/WhatsApp em produção (módulo 9)
- Credenciais reais; mover `run_agent` para fila (Celery/RQ) para evitar timeout.
- Templates Meta para janela >24h, métricas de SLA.
- Manter `tools.py` como única ponte com o ORM.
- **Testes:** ferramentas com dados reais, handoff, não inventar preços/datas.

### Fase 8 — Design e loja final (módulos 14, 1, 2)
- Preview do personalizador, upload de arte, regras de compatibilidade.
- Skeleton loaders, estados vazios, design system documentado, fotos/textos reais.
- **Testes:** responsividade, acessibilidade AA, `prefers-reduced-motion`.

### Fase 9 — Infra, segurança e lançamento (módulos 16, 13, 17)
- Postgres, Redis, fila, monitoramento (Sentry), CI/cobertura, rate limit HTML, 2FA.
- Testes completos, otimização, documentação de deploy.
- **Testes:** suíte completa em staging, backup restore, HTTPS.

## 6. Critérios de conclusão por fase

1. Executar testes da suíte e corrigir falhas antes de avançar.
2. Verificar que as funcionalidades anteriores continuam funcionando.
3. Documentar o que foi implementado neste arquivo e no `docs/` correspondente.
4. Informar explicitamente o que depende de credenciais, serviços externos ou
   decisão da proprietária.
5. Nenhuma funcionalidade é considerada concluída apenas pela existência da tela.
