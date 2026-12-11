# Auditoria de pré-produção — Fran Menezes Doceria

**Data:** 23/11/2026  
**Modo:** somente leitura. **Nenhum deploy foi executado, nenhuma credencial real foi usada e nenhum arquivo de código foi modificado.**  
**Validação de referência:** 269/269 testes automatizados OK, `check` limpo, `makemigrations --check` limpo, `PRAGMA integrity_check = ok`.

> Observação: o último item do pedido estava truncado (“Prepare plano de…”). Interpretou-se como **plano de rollout/rollback e contingência**, incluído na seção 6.

## Veredito executivo

| Área | Classificação |
|---|---|
| Banco, migrations e integridade | **PRONTO** (com ressalvas de PostgreSQL) |
| Transações/concorrência sob PostgreSQL | **ATENÇÃO** (1 bloqueante: estorno concorrente) |
| Backups (criação) / restauração | **ATENÇÃO / BLOQUEANTE** |
| Segurança — CSRF, XSS, SQLi, upload, HMAC | **PRONTO** |
| Segurança — autorização e dependências | **BLOQUEANTE** |
| Integrações reais (MP, WhatsApp, SMTP, Instagram, Groq) | **BLOQUEANTE / DEPENDE DE CREDENCIAIS** |
| Infraestrutura documentada | **ATENÇÃO** (falta `gunicorn`, proxy, monitoramento) |
| Experiência do cliente | **ATENÇÃO** (dado de debug publicado) |
| Preparação operacional | **BLOQUEANTE** (dados reais e equipe não cadastrados) |

**Conclusão: o projeto NÃO está pronto para produção.** A base técnica é sólida e testada, mas existem bloqueantes de segurança, dependências desatualizadas com CVEs, restauração não testada, credenciais ausentes e dados de debug no banco real.

---

## 1. Banco de dados e produção

### Compatibilidade PostgreSQL — ATENÇÃO

Positivo: `dj_database_url` + `psycopg[binary]`, `USE_TZ=True`, `JSONField` padrão (vira `jsonb`), `CheckConstraint` e `UniqueConstraint` condicionais, buscas com `icontains`/`iexact`, agregações e `date__range` geradas pelo ORM. **Nenhum SQL cru, `PRAGMA`, `ROWID` ou `strftime` SQL no código de produção** — apenas no comando de backup, de forma explícita.

Divergências reais a tratar:
1. `apps/whatsapp/models.py:112` — `ordering = ["-last_message_at", "-created_at"]` com campo anulável: SQLite ordena NULL por último em DESC; PostgreSQL ordena NULL **primeiro**. Conversas sem mensagem apareceriam no topo em produção. Usar `F("last_message_at").desc(nulls_last=True)`.
2. `apps/marketing/models.py:142` — mesmo problema em `Testimonial.date` (anulável).
3. `select_for_update()` é no-op em SQLite: a suíte roda em `:memory:` e **não comprova** o comportamento de concorrência que será usado no PostgreSQL.

### Migrations — PRONTO

42 migrations locais, sequenciais, todas aplicadas; `makemigrations --check` sem drift; `RunPython` apenas nos seeds `catalog/0002` e `website/0003` (reversíveis); `AlterField` apenas opções, sem troca de tipo de dado; dependências cruzadas sem ciclo.

### Transações, concorrência e integridade — ATENÇÃO (1 BLOQUEANTE)

Bom desenho: `@transaction.atomic` + `select_for_update` em estoque, checkout, transição de status, webhook e fidelidade; idempotência por `reference` única em `StockMovement`, `StockReservation`, `ProductionTask` e `WebhookEvent`; `F("used_count")+1`.

**BLOQUEANTE — estorno concorrente:** `apps/payments/services.py::refund_payment` não faz lock da transação e usa check-then-act sobre `refund_references` (JSONField, sem constraint). Duas requisições simultâneas podem emitir **dois estornos reais** no Mercado Pago. Corrigir com `select_for_update`, tabela de referências com `UniqueConstraint` e chamada HTTP fora da transação.

Outros pontos: check-then-create em webhooks/reservas/movimentações pode gerar `IntegrityError` não tratado; HTTP externo dentro de `atomic` mantém conexão/lock; ordem de locks de estoque inconsistente entre reserve/consume/release (risco de deadlock); validação de estoque no checkout lê saldo sem lock; `AccountReceivable` não tem `UniqueConstraint(order, status)`.

### Backups e restauração — BLOQUEANTE

Criação funciona (`backup_db`: SQLite/memória/PG, gzip, retenção de 14 dias, 11 arquivos em `backups/`). **Não existe comando `restore_db`, nem procedimento documentado, nem teste de restore.** Branch SQLite usa cópia de arquivo (seguro hoje porque `journal_mode=delete`; inseguro se WAL for ativado). Sem criptografia, checksum, permissão `0600`, cópia offsite ou alerta de falha do cron.

Recomendações P0: implementar restore em banco temporário e testar mensalmente; documentar `pg_restore/psql --clean --if-exists`; usar `Connection.backup()` no SQLite; `sslmode=require`; cópia offsite e alerta.

---

## 2. Segurança

### BLOQUEANTES

1. **RBAC ignorado nas APIs administrativas.** `apps/core/api_views.py:56`, `apps/orders/api_views.py:142,154,160,172` e `apps/finance/api_views.py:27` usam apenas `IsAdminUser` (= `is_staff`). Qualquer Atendente/Produção/Financeiro consegue ler auditoria (e-mails/IPs), todos os clientes, todos os pedidos e o resumo financeiro pela API. Aplicar permissão por modelo (`DjangoModelPermissions` ou permission customizada) e testar por papel.
2. **Login do painel sem rate limit.** `apps/admin_panel/views.py:74` — `/painel/login/` aceita força bruta ilimitada. Reutilizar `RateLimitedLoginView`.
3. **Dependências com CVEs.** `requirements.txt` fixa `djangorestframework>=3.16,<3.17` (instalada 3.16.1) e `Pillow>=11,<12` (instalada 11.3.0). OSV em 23/11/2026 aponta 4 advisories no DRF (2 HIGH) e 41 HIGH/CRITICAL no Pillow — incluindo processamento de imagens não confiáveis que o sistema realmente faz. Atualizar para DRF 3.18.2 e Pillow 13.0.0 e rodar a suíte.

### ATENÇÃO

- `dashboard` e `image_reorder` têm apenas `@painel_required` (dashboard expõe receita/lucro a qualquer staff; reordenação é escrita sem `change_galleryimage`).
- Redirect aberto em `apps/admin_panel/views.py:81` (`next`) e `generic.py:97` (`//evil.com`). Usar `url_has_allowed_host_and_scheme`.
- Schema/OpenAPI público (`SPECTACULAR_SETTINGS` sem `SERVE_PERMISSIONS`).
- `SECRET_KEY` com fallback inseguro em `base.py` e `DEBUG=True` por padrão em desenvolvimento — aceitável em dev, mas remover o fallback.
- `.env.example` não documenta `TRUST_X_FORWARDED_FOR` / `TRUSTED_PROXY_IPS`.
- IP de auditoria (`core/audit.py:9`) confia em `X-Forwarded-For` sem proxy confiável (diferente do limiter de login).
- Consentimento de marketing retirado em `/conta/privacidade/` não sincroniza `Customer.accepts_marketing` → cliente continua na audiência.
- Exportação/anonimização (LGPD) não cobre `Conversation`/`Message`, `AuditLog`, `PaymentTransaction.raw_payload`, `WebhookEvent.payload` e `LabConversation.customer_data`.
- Webhook MP: `filter().first()` + `create()` sem `get_or_create` (corrência); sem janela de frescor de `ts`; fallback de `event_id` derivado pode colidir.
- WhatsApp aceita SHA-1 legado e não tem throttle próprio.
- Cache `LocMemCache` por padrão: com 3 workers, rate limits são por processo. `cache.get()+set()` não é atômico.
- Mídia em produção depende de configuração externa do Nginx (não verificável localmente).

### OK

CSRF (apenas webhooks assinados são `csrf_exempt`), XSS (nenhum `|safe` sem sanitização; `bleach` no conteúdo legal; `escapejs` no JSON-LD), SQL Injection (nenhum raw SQL com entrada), validação real de imagem (Pillow `verify()`, extensão e tamanho), HMAC dos dois webhooks com comparação constante, cookies/HSTS/SSL em produção, integridade de preços no backend.

---

## 3. Requisitos de integração (checklist para o cliente)

| Integração | Status | Requisitos / pendências |
|---|---|---|
| **Mercado Pago** | Estrutura pronta, desativada | `ACCESS_TOKEN`, `PUBLIC_KEY`, `WEBHOOK_SECRET`, `INTEGRATION_ID`, `SITE_URL`; token com permissão de criar pagamento/preferência/**estorno**; webhook `payment` em `https://<domínio>/webhooks/mercadopago/`; validar com token `TEST-` antes de `APP_USR-`; enviar `X-Idempotency-Key` nos estornos; `pix_expires_at` depende da config da conta; sem flag de sandbox no código. |
| **WhatsApp Cloud API** | Estrutura pronta, desativada | App Meta em modo produção; escopos `whatsapp_business_messaging`/`whatsapp_business_management`; WABA vinculada; número verificado; `ACCESS_TOKEN`, `PHONE_NUMBER_ID`, `APP_SECRET`, `WEBHOOK_VERIFY_TOKEN`; webhook de WABA; **templates aprovados em pt-BR para mensagens fora da janela de 24h — não implementado no código**; revisar `v21.0` (Graph descontinua versões); `BUSINESS_ACCOUNT_ID` é lido mas não usado. |
| **Instagram Graph API** | Não implementado (cadastro manual) | Hoje há modelo `InstagramPost` com CRUD manual. Para API: conta Business/Creator, Facebook Page vinculada, token de longa duração com renovação, escopos `instagram_basic`/`pages_show_list`/`pages_read_engagement`, App Review, webhooks de mídia e política de curadoria. Decisão de produto: manter manual ou investir. |
| **SMTP** | Backend console (bloqueante) | Provedor real, `EMAIL_BACKEND`, `EMAIL_HOST`, porta 587/TLS (ou 465/SSL — não suportado por variável hoje), `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`, DNS **SPF/DKIM/DMARC**, `EMAIL_TIMEOUT`. Falhas de envio hoje são silenciosas (`fail_silently=True`) — logar/alertar. |
| **Groq** | Configurado e testado com mocks e chamadas ao vivo no laboratório | `GROQ_API_KEY`, `GROQ_MODEL=openai/gpt-oss-120b`, `GROQ_TIMEOUT`, `GROQ_MAX_TOKENS`; ~8000 TPM observados (429 tratado); modelo é não determinístico e às vezes descreve ações em vez de chamar a ferramenta; rate limit depende de Redis para ser global. |

---

## 4. Infraestrutura

- **VPS:** mínimo 1 vCPU/1 GB/20 GB; recomendado 2 vCPU/2–4 GB/40 GB SSD. Ubuntu 22.04/24.04 ou Debian 12, PostgreSQL 14+, Nginx, certbot, **`postgresql-client` para `pg_dump`** (falta no `DEPLOY.md`), git. Postgres apenas em `127.0.0.1`, UFW 22/80/443.
- **Gunicorn/WhiteNoise:** WSGI/ASGI corretos, WhiteNoise middleware + `CompressedManifestStaticFilesStorage`. **BLOQUEANTE: `gunicorn` não está em `requirements.txt`** — o systemd do `DEPLOY.md` falharia. Nginx e WhiteNoise servem `/static/` ao mesmo tempo: escolher um. `collectstatic` obrigatório a cada deploy com mudança de estáticos.
- **Proxy:** `SECURE_PROXY_SSL_HEADER` está correto, mas `TRUST_X_FORWARDED_FOR=False` faz o rate limit de login usar `REMOTE_ADDR=127.0.0.1` para todos; configurar `TRUST_X_FORWARDED_FOR=True` e `TRUSTED_PROXY_IPS=127.0.0.1`.
- **HTTPS:** `SECURE_SSL_REDIRECT`, HSTS 1 ano + subdomínios + **preload** fixos. Só ativar preload após confirmar HTTPS em todos os subdomínios. Garantir `certbot.timer`.
- **Logs:** console + `RotatingFileHandler(10 MB×5)`; falta definir owner/permissões para `www-data` e logs do gunicorn/Nginx.
- **Mídia:** `FileSystemStorage`, `upload_to` por prefixo, validador seguro. **Backup do banco não cobre `media/`**; sem object storage/CDN/thumbnails; permissões não documentadas.
- **Tarefas assíncronas:** não há Celery/RQ/Redis. Há chamadas síncronas reais: Groq no webhook do WhatsApp (até 3 rodadas + envio, com gunicorn `--timeout 60`), `send_mail` sem `EMAIL_TIMEOUT` e `_api` do MP com 20 s dentro de transação. **Recomendado mover `run_agent` e e-mail para fila** antes de volume; webhook do MP pode permanecer síncrono com 502→retry.
- **CI/monitoramento:** inexistentes. `/health/` está pronto (503 se o banco cair), mas sem probe externo/alerta; sem Sentry; sem pipeline. Mínimo: GitHub Actions com `test`, `check --production`, `makemigrations --check`, `pip check`, `pip-audit`, e uptime check + coletor de erros.

---

## 5. Experiência do cliente

Pronto: catálogo com busca/filtros/ordenação/paginação e estados vazios; produto com galeria/lightbox, opções, preview de preço, avaliações e schema.org; carrinho/cupom (revalidado no checkout); checkout transacional com LGPD e estoque; confirmação; rastreamento público com UUID, TTL 30 dias, throttle e sem PII; mensagens renderizadas na base.

Playwright (1440/768/390): 200 OK, 0 overflow, 0 erros de console, 0 imagens sem `alt`, contraste **5,48:1**, menu/lightbox/reduced-motion OK.

Ajustes:
- **BLOQUEANTE: “Produto debug” (R$ 50,00) está publicado no banco real** — remover antes da abertura.
- `intro.js:75-76` — fallback `sendBeacon` faz POST sem CSRF (403 observado). Simplificar para `fetch(..., {keepalive:true})` sem beacon.
- Checkout sem `aria-describedby`/`aria-invalid` nos campos com erro; lightbox sem focus trap; `<img src="">` no lightbox gera request quebrada.
- JS não minificado (~29 KB); fontes do Google render-blocking (sem `font-display` local/preload).

---

## 6. Preparação operacional

### Dados a cadastrar antes da abertura

- [ ] Remover `Produto debug`, `Farinha debug`, usuários/clientes/sessões de teste e reduzir 6 superusers para **1**.
- [ ] Produtos reais: nome, slug, descrição, preço, prazo, alérgenos, foto principal + galeria.
- [ ] Categorias (conferir seeds e "Salgados" inativa), grupos de opções e acréscimos.
- [ ] Ingredientes com unidade, quantidade, mínimo, custo e fornecedor.
- [ ] Fichas técnicas com rendimento, mão de obra e embalagem; revisar preços contra margem.
- [ ] Estoque inicial via movimentações de entrada.
- [ ] Capacidade: dias/horários, bloqueios, antecedência mínima, `closed_dates` do agente.
- [ ] Frete real, mínimo para grátis e instruções de retirada (hoje “A combinar”).
- [ ] Campanhas/cupons de lançamento (opcional).
- [ ] Contato real no `.env` (WhatsApp, endereço, horários, e-mail, Maps, `SITE_URL`).
- [ ] Conteúdo: `HomeContent` (headline/story), diferenciais, depoimentos, Instagram, textos legais revisados juridicamente.
- [ ] Recompensas de fidelidade reais.

### Permissões da equipe

5 papéis existem (`Proprietário`, `Administrador`, `Atendente`, `Produção`, `Financeiro`) e `setup_roles` é idempotente, mas **nenhum usuário está atribuído a grupo** e há 6 superusers (bypass total do RBAC). Ajustes necessários: reduzir superusers; dar `change_order` ao Financeiro e não ao Atendente para `order_mark_paid`; separar permissões de leitura/escrita em contas e API; garantir `add_stockmovement` para Produção; proteger `dashboard` e `image_reorder`.

### Financeiro

Cálculos consistentes e ressalvas explícitas (“não é lucro”), mas **sem dados reais** para validar (0 pedidos, 0 transações, 0 despesas). Pequeno ajuste de rótulo: card do DRE diz “Saldo estimado” onde a apuração é de caixa.

### Plano de rollout, rollback e contingência

1. **Pré-deploy:** backup banco + `media/`; `pip install -r requirements.txt` com DRF/Pillow atualizados e gunicorn; `npm run build:css`; `collectstatic`.
2. **Staging:** migrar em cópia do banco; rodar 269 testes; validar pedido ponta a ponta (carrinho → checkout → webhook mock → estoque → financeiro → e-mail em locmem); validar intro/mobile/lightbox.
3. **Limpeza:** remover dados debug e superusers extras **antes** de importar dados reais.
4. **Deploy:** `git pull`, `migrate`, `collectstatic`, `systemctl restart gunicorn`; Nginx + Certbot; configurar `TRUST_X_FORWARDED_FOR`.
5. **Pós-deploy:** checar `/health/`, `/`, `/cardapio/`, `/painel/`, webhooks (challenge/assinatura inválida), `/robots.txt`, `/sitemap.xml`, logs e certificado.
6. **Rollback:** parar gunicorn → restaurar backup do banco em janela de manutenção → restaurar `media/` do backup → voltar release anterior do código → `migrate` se necessário → reiniciar e repetir checagens. **Ensaiar esse procedimento antes do go-live** (hoje não existe restore testado).
7. **Contingência:** se pagamento falhar, pedidos ficam `Aguardando pagamento` e a equipe contata o cliente (não cobrar indevidamente); se WhatsApp falhar, site e e-mail seguem operando; se SMTP falhar, logar/alertar e usar contato manual; se o banco cair, `/health/` devolve 503 e o monitor avisa.

---

## Priorização final

**P0 — antes de qualquer go-live**
1. Atualizar DRF 3.18.2 e Pillow 13.0.0; adicionar `gunicorn` e `redis` ao `requirements.txt`.
2. Permissões granulares nas APIs DRF + rate limit no login do painel.
3. Restauração de backup implementada e testada; backup de `media/`.
4. Corrigir estorno concorrente (`select_for_update` + constraint + HTTP fora da transação).
5. Limpar dados debug e reduzir superusers; preencher `SECRET_KEY`, `ALLOWED_HOSTS`, `SITE_URL`.
6. Configurar SMTP real com SPF/DKIM/DMARC.

**P1 — primeiro endurecimento**
7. Redis obrigatório para caches de segurança; `get_or_create` nos check-then-create.
8. `nulls_last` na ordenação de `Conversation` e `Testimonial`; locks de estoque ordenados; `UniqueConstraint` em recebível.
9. Sync de consentimento e anonimização LGPD completa; IP de auditoria com proxy confiável.
10. Fila para `run_agent`/e-mail; CI + Sentry + uptime check.

**P2 — qualidade**
11. Fallback `sendBeacon` da intro; focus trap e `aria-describedby`; minificar JS; fontes locate/preload; storage de mídia + CDN.
12. Decidir Instagram Graph API; revisar versão Graph `v21.0` e modelo Groq; documentar política do laboratório.

---

## Status final

**NÃO APROVADO PARA PRODUÇÃO.** Os bloqueantes acima são de segurança, dependências, recuperação e dados operacionais. Nenhum deles foi corrigido nesta auditoria (somente leitura), conforme solicitado.

---

## Atualização — Etapa 4 (23/11/2026, após a auditoria)

> O histórico acima foi preservado integralmente. Esta seção registra somente o estado
> posterior às correções. Relatório completo: `docs/RELATORIO_CORRECOES_P0.md`.

| P0 | Situação após a Etapa 4 | Evidência |
|---|---|---|
| P0-1 Dependências | **Corrigido** | DRF 3.18.3, Pillow 13.0.0, certifi ≥ 2026.10.18; `pip-audit` limpo |
| P0-2 RBAC nas APIs | **Corrigido** | `HasModelPermission` + 5 testes; staff sem permissão → 403 |
| P0-3 Rate limit do painel | **Corrigido** | `RateLimitedPanelLoginView`; 44 testes do painel OK |
| P0-4 Backup/restauração | **Corrigido** | mídia + SHA-256 + manifesto + log + retenção; ensaio isolado com `integrity_check=ok` |
| P0-5 Estornos concorrentes | **Corrigido** | `RefundRecord` + migration 0003; API fora da transação; 7 testes de concorrência/resposta incerta |
| P0-6 Gunicorn | **Corrigido no código** | gunicorn 23.0.0 + `config/gunicorn_conf.py`; systemd/Nginx documentados; startup real fica para a VPS |
| P0-7 Dados de debug | **Corrigido conforme autorização** | 8 registros excluídos com backup e fixture de reversão; 43 logs e 53 sessões preservados |
| P0-8 Configuração de produção | **Documentação pronta** | `.env.example` revisado + `docs/CHECKLIST_CONFIGURACAO_PRODUCAO.md`; credenciais reais pendentes |

**Validação final:** 286/286 testes OK (10 execuções estáveis), `check` e `check --production`
limpos, `makemigrations --check --dry-run` limpo, `pip check`/`pip-audit` limpos,
`PRAGMA integrity_check = ok` no banco real.

**Pendências que impedem o go-live (tarefas de deploy, não código):** preencher credenciais
reais, validar Gunicorn e healthcheck na VPS Linux, configurar Nginx/TLS e webhooks, repetir o
ensaio de restauração no host final e confirmar a conta `aureliosouusaif@gmail.com` (id=3).
**Nenhum deploy, pagamento, estorno ou mensagem real foi executado nesta etapa.**

---

## Atualização — Etapa 6 (23/11/2026, validação PostgreSQL)

> O histórico acima foi preservado. Relatório completo:
> `docs/RELATORIO_MIGRACAO_POSTGRESQL.md`.

| Item da auditoria original | Situação após a Etapa 6 |
|---|---|
| `select_for_update()` no-op em SQLite (item 3 da compatibilidade) | **Comprovado em PostgreSQL 16.16**: `LockNotAvailable` em conexão concorrente e dois processos gerando **um único** estorno com mock |
| Duas requisições simultâneas de estorno (bloqueante P0-5) | Confirmado resolvido também em PostgreSQL: `UniqueConstraint` + lock, sem reembolso duplicado |
| Ordenação com NULL em `Conversation`/`Testimonial` (P1, itens 1–2) | **Corrigido** com `nulls_last=True` e migrations `whatsapp.0003` / `marketing.0008`; divergências não reapareceram |
| Backup/restauração em PostgreSQL | Ensaio em banco separado: checksum conferido, contagens idênticas |
| Suíte em PostgreSQL | **286/286 OK** (com `pg_dump` no PATH e testes de backup tornados engine-agnósticos) |
| SQLite original | Inalterado: mesmo SHA-256 antes/depois, nenhuma migration executada nele |

**Pendência:** a validação foi feita em Windows com PostgreSQL portátil; Gunicorn/systemd,
Nginx, TLS, domínio e credenciais reais seguem dependendo da VPS Ubuntu. **Nenhum deploy
foi executado.**

---

## Atualização — Etapa 7 (26/11/2026, pendências P1/P2 locais)

Correções adicionais executadas neste host (nenhuma credencial, deploy ou banco real
modificado):

| Item da auditoria | Situação | Evidência |
|---|---|---|
| Consentimento de marketing retirado em `/conta/privacidade/` não sincronizava `Customer.accepts_marketing` (P1 #9) | **Corrigido** | `apps/accounts/views.py::update_consent` agora atualiza o `Customer` vinculado quando `kind == "marketing"`; 2 testes em `PrivacyTests` cobrem aceitar/retirar e garantem que outros consentimentos não afetam a audiência |
| Redirect aberto em `apps/admin_panel/generic.py:97` (`next` com `//evil.com`) | **Corrigido** | `url_has_allowed_host_and_scheme` com host atual e `require_https=request.is_secure()`; 3 testes em `GenericRedirectTests` |
| Fallback `sendBeacon` da intro fazia POST sem CSRF → 403 (P2 #11) | **Corrigido** | `static/js/intro.js` mantém apenas `fetch(..., {keepalive:true})` com GET; a navegação prossegue mesmo se falhar |
| `<img src="">` no lightbox gerava request quebrada e não havia focus trap (P2 #11) | **Corrigido** | `templates/base.html` sem `src` inicial; `static/js/main.js` usa `removeAttribute("src")` ao fechar e aprisiona `Tab`/`Shift+Tab` nos botões visíveis do diálogo |

**Validação:** 320/320 testes OK em `--settings=config.settings.testing`.
Não foi possível validar no navegador contra o `db.sqlite3` real: ele está deliberadamente
na migration 64 (`website_storeprofile` ainda não existe) e não foi alterado, conforme a
regra de preservação. A verificação visual depende do staging em PostgreSQL/Linux.

**Permanece em aberto:** fila para `run_agent`/e-mail, Redis nos caches de segurança,
`get_or_create` nos check-then-create, anonimização LGPD de `Conversation`/`AuditLog`/
`raw_payload`, CI/Sentry/uptime, além de todas as pendências humanas de domínio,
credenciais e conta id=3.

