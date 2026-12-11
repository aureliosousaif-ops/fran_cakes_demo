# Relatório de correções P0 — Fran Menezes Doceria

**Data:** 23/11/2026  
**Escopo:** oito bloqueantes P0 da `docs/AUDITORIA_PRE_PRODUCAO.md`.  
**Restrições respeitadas:** sem deploy, sem pagamentos/estornos/mensagens reais, sem
credenciais reais expostas, nenhum teste removido, nenhuma migration existente recriada,
banco e funcionalidades preservados.

## Backups e ponto de retorno

| Artefato | Finalidade |
|---|---|
| `backups/fran-20261123-112756.sqlite3.gz` | banco antes de qualquer alteração |
| `backups/p0_antes_20261123.zip` | snapshot do código antes das alterações |
| `backups/fran-20261123-123835.sqlite3.gz` + `manifest-…json` + `media-…tar.gz` | banco/mídia imediatamente antes da limpeza P0-7 |
| `backups/cleanup_debug_20261123-123908.json` | fixture JSON para revert a exclusão (`loaddata`) |

---

## P0-1 — Dependências vulneráveis

- **Problema original:** DRF 3.16.1 e Pillow 11.3.0 com alertas de segurança.
- **Causa:** pins desatualizados; `certifi` 2026.7.22 também vulnerável (descoberto pelo `pip-audit`).
- **Correção:** `djangorestframework>=3.18.2,<3.19` (instalado 3.18.3),
  `Pillow>=13.0.0,<14.0` (instalado 13.0.0), `certifi>=2026.10.18`, `gunicorn>=23.0,<24.0`.
- **Arquivos:** `requirements.txt`.
- **Testes/evidências:** `pip check` → *No broken requirements found*;
  `pip-audit` → *No known vulnerabilities found*; suíte 269/269 OK logo após a etapa;
  upload/imagem e APIs seguem verdes na suíte final (286/286).
- **Status:** **resolvido**.

## P0-2 — RBAC nas APIs administrativas

- **Problema original:** `IsAdminUser` permitia qualquer `is_staff` ler auditoria, pedidos,
  clientes e financeiro.
- **Causa:** autorização por tipo de usuário, sem verificação de permissão por modelo.
- **Correção:** nova permissão `HasModelPermission` (`app.codename` definido na view),
  aplicada a auditoria (`core.view_auditlog`), pedidos (`orders.view_order`),
  clientes (`customers.view_customer`) e financeiro (`finance.view_expense`). Views continuam
  somente leitura (POST/PUT/PATCH/DELETE → 405).
- **Arquivos:** `apps/core/permissions.py` (novo), `apps/core/api_views.py`,
  `apps/orders/api_views.py`, `apps/finance/api_views.py`, `apps/core/tests_rbac_api.py` (novo).
- **Testes/evidências:** 5 testes RBAC (anônimo → 401, cliente → 403, staff sem permissão → 403,
  staff com permissão → 200, superuser → 200, métodos de escrita → 405), todos OK.
- **Status:** **resolvido**.

## P0-3 — Rate limit do login administrativo

- **Problema original:** login do painel sem limite de tentativas e com `X-Forwarded-For` confiável.
- **Causa:** view própria sem throttling e redirecionamento `next` sem validação.
- **Correção:** `RateLimitedPanelLoginView` reaproveita `RateLimitedLoginView` de `/conta/entrar/`;
  `next` validado por `url_has_allowed_host_and_scheme`; contas não-staff são recusadas; IP só
  considera `X-Forwarded-For` quando `TRUST_X_FORWARDED_FOR=True` **e** `REMOTE_ADDR` está em
  `TRUSTED_PROXY_IPS`. A mesma regra foi aplicada ao `client_ip()` do `AuditLog`.
- **Arquivos:** `apps/admin_panel/views.py`, `apps/admin_panel/urls.py`,
  `templates/admin_panel/login.html`, `apps/admin_panel/tests.py`, `apps/core/audit.py`.
- **Testes/evidências:** 44 testes do painel OK, incluindo bloqueio após tentativas repetidas,
  spoof de XFF sem reset de contador, login válido e open redirect bloqueado.
- **Status:** **resolvido**.

## P0-4 — Backup e restauração

- **Problema original:** não existia restauração testada e o backup não cobria `media/`.
- **Causa:** comando antigo gerava apenas o dump comprimido do banco.
- **Correção:** `backup_utils.py` (SHA-256, manifesto, log, retenção por data, archive de mídia),
  `backup_db` reescrito (snapshot SQLite via `Connection.backup()`, `pg_dump` sem owner/privileges,
  `dumpdata` em memória) e novo `restore_db` (somente destino isolado, exige `--confirm-replace`
  para sobrescrever banco/mídia atuais, valida checksum e roda `PRAGMA integrity_check`).
- **Arquivos:** `apps/core/backup_utils.py`, `apps/core/management/commands/backup_db.py`,
  `apps/core/management/commands/restore_db.py`, `apps/core/tests_backup.py`, `docs/DEPLOY.md`.
- **Testes/evidências:** 2 testes de ensaio isolado OK — banco restaurado com `integrity_check=ok`,
  registro íntegro, `media/foto.txt` restaurado, recusa em sobrescrever banco atual.
  Ensaio real executado em `/tmp` com o backup `fran-20261123-112756.sqlite3.gz`.
- **Status:** **resolvido** (ensaio na VPS permanece como tarefa de deploy).

## P0-5 — Estornos concorrentes

- **Problema original:** duas requisições simultâneas podiam emitir dois reembolsos reais.
- **Causa:** `refund_payment` fazia check-then-act sobre `refund_references` (JSONField, sem
  constraint) e mantinha lock/transação durante a chamada HTTP.
- **Correção:** modelo `RefundRecord` (migration `payments/0003_refundrecord.py`) com
  `reference` única e `UniqueConstraint(transaction, status='pending')`. Fluxo em três fases:
  1) validação + reserva com `select_for_update` e gravação do registro pendente;
  2) chamada ao provedor **fora** da transação;
  3) aplicação dos efeitos locais com lock e marcação do registro como `success`.
  Falhas confirmadas (4xx/erro de conexão) ficam `failed` e permitem nova referência;
  timeouts e 5xx ficam `uncertain` e **bloqueiam novas tentativas** até conciliação manual
  (`RefundUncertainError`). Parâmetro renomeado de `transaction` para `payment` para não
  sombrear `django.db.transaction`.
- **Arquivos:** `apps/payments/models.py`, `apps/payments/migrations/0003_refundrecord.py`,
  `apps/payments/services.py`, `apps/payments/tests_refund_concurrency.py` (novo).
- **Testes/evidências:** 7 testes de concorrência/resposta incerta + 15 testes de pagamento,
  todos OK. Dois testes determinísticos (reentrância com a mesma referência e com referência
  distinta) comprovam **uma única chamada à API** e um único `RefundRecord`; dois testes com
  threads reais confirmam o invariante "nunca dois estornos"; cobertura de Timeout, HTTP 503
  e retry após falha confirmada. Nenhum estorno real foi executado.
- **Observação de ambiente:** o SQLite shared-cache usado nos testes bloqueia até leituras
  quando outro thread escreve; os testes tratam isso como perda de corrida e a prova
  determinística não depende de timing. Em PostgreSQL a leitura não bloqueia.
- **Status:** **resolvido**.

## P0-6 — Gunicorn

- **Problema original:** ausência do Gunicorn no `requirements.txt` e config de produção rasa.
- **Correção:** `gunicorn>=23.0,<24.0` (instalado 23.0.0), `config/gunicorn_conf.py` com
  bind local, `gthread`, workers/threads via env, timeout 120s, renovação de workers, logs,
  `forwarded_allow_ips` a partir de `TRUSTED_PROXY_IPS`. Systemd e Nginx documentados com
  `EnvironmentFile`, `ExecReload`, healthcheck e `certbot`; modo `runserver` local intacto.
- **Arquivos:** `requirements.txt`, `config/gunicorn_conf.py` (novo), `docs/DEPLOY.md`.
- **Testes/evidências:** `pip check` limpo; `gunicorn_conf` importado e validado
  (`127.0.0.1:8000`, 3×2 `gthread`); `config.wsgi:application` carregado com
  `config.settings.production`; `check --production` limpo.
- **Pendência de deploy:** o binário do Gunicorn depende de `fcntl` e **não executa no Windows**.
  A inicialização real (`--check-config` + `curl /health/`) deve ser feita na VPS Linux;
  não é bloqueante de código.
- **Status:** **resolvido no código**; validação de processo fica para o deploy.

## P0-7 — Limpeza dos dados de debug

- **Problema original:** produto/insumo debug, seis superusers e usuários de teste no banco real.
- **Causa:** dados criados durante QA/Playwright/ teste Groq permaneceram no SQLite.
- **Correção:** classificação prévia (tabela abaixo), autorização explícita do usuário e
  comando `cleanup_debug_data` com dry-run por padrão, guardas (pedidos/pagamentos/proteção de
  e-mails/receitas/estoque) e fixture JSON de reversão.
- **Arquivos:** `apps/core/management/commands/cleanup_debug_data.py` (novo),
  `backups/cleanup_debug_20261123-123908.json`, `logs/cleanup_debug_data.log`.
- **Testes/evidências:** dry-run listou exatamente 8 registros; `--confirm` removeu 8;
  verificação pós-limpeza: 3 usuários, 1 cliente, 0 produtos, 0 insumos, **43 `AuditLog` e
  53 sessões preservados**, 0 pedidos/pagamentos/recebíveis/despesas/webhooks afetados.
  `PRAGMA integrity_check = ok` no banco real.

### Tabela de classificação

| Registro | Classificação | Decisão |
|---|---|---|
| Product id=12 `Produto debug` (R$ 50, 23/11), sem itens/imagens/avaliações | Teste confirmado | **Excluído** |
| Ingredient id=1 `Farinha debug` (23/11), sem receitas/movimentos/reservas | Teste confirmado | **Excluído** |
| User id=4 + Customer id=1 `browser…@example.com` | Teste confirmado | **Excluídos** |
| User id=9 `debug@example.com` (superuser) | Teste confirmado | **Excluído** |
| User id=8 `groq-order@example.com` (superuser) | Teste confirmado | **Excluído** |
| User id=7 `groq-live@example.com` (superuser) | Teste confirmado | **Excluído** |
| User id=6 `verificador@example.com` (superuser) | Teste confirmado | **Excluído** |
| User id=2 `aureliosousaif@gmail.com` (superuser, login recente) | Dado legítimo | **Mantido** |
| User id=3 `aureliosouusaif@gmail.com` (typo, nunca logou) | Necessita confirmação | **Mantido** (sinalizado) |
| User id=5 + Customer id=2 `aureliorodriguesdesousa11@gmail.com` | Dado legítimo (decisão do usuário) | **Mantidos** |
| 43 `AuditLog` e 53 sessões | Histórico legítimo | **Mantidos** |

**Dados que não puderam ser classificados sem a cliente:** apenas a conta id=3 (possível
typo/duplicata de e-mail real). Não foi excluída e segue sinalizada no checklist de deploy.
- **Status:** **resolvido conforme autorização**; única ressalva registrada acima.

## P0-8 — Configuração de produção

- **Problema original:** `.env.example` sem `TRUST_*`, SEM checklist e valores que podiam ser
  confundidos com reais.
- **Correção:** `.env.example` reescrito com descrições, domínios demonstrativos reservados
  (`.invalid`) e campos de credencial vazios; `TRUST_X_FORWARDED_FOR`, `TRUSTED_PROXY_IPS`,
  variáveis do Gunicorn e `BACKUP_DIR` documentados. Novo
  `docs/CHECKLIST_CONFIGURACAO_PRODUCAO.md` com pendências por provedor e ordem de deploy.
  Confirmado `.gitignore` (`.env`, `.env.*`, exceto `.env.example`).
- **Arquivos:** `.env.example`, `.gitignore` (verificado, sem alteração necessária),
  `docs/CHECKLIST_CONFIGURACAO_PRODUCAO.md` (novo).
- **Testes/evidências:** nenhuma credencial inventada; nenhuma chave impressa.
- **Status:** **documentação pronta**; preenchimento depende da cliente/provedores.

---

## Validação final consolidada

| Verificação | Resultado |
|---|---|
| Suíte completa (`manage.py test --settings=config.settings.testing`) | **286/286 OK** (10 execuções consecutivas estáveis) |
| RBAC + login/rate limit + concorrência + backup (88 testes) | **OK** |
| Upload/imagem (`ImageUploadSecurityTests`, 3 testes) | **OK** |
| `pip check` | *No broken requirements found* |
| `pip-audit` | *No known vulnerabilities found* |
| `python manage.py check` | 0 issues |
| `python manage.py check --settings=config.settings.production` | 0 issues (com `SECRET_KEY`/`ALLOWED_HOSTS` temporários apenas para o check) |
| `python manage.py makemigrations --check --dry-run` | *No changes detected* |
| Config Gunicorn + WSGI de produção | OK (binário indisponível no Windows) |
| `PRAGMA integrity_check` no banco real | `ok` |

## Pendências de credenciais (nenhuma inventada)

`SECRET_KEY`, `ALLOWED_HOSTS`, `SITE_URL`, `DATABASE_URL`, contatos oficiais da marca,
Mercado Pago (token/chave/segredo HMAC/integration id), WhatsApp Cloud API (token, phone number
id, business account id, verify token, app secret), SMTP, IA (se ativada) e domínios reais de
webhook. Detalhes e ordem em `docs/CHECKLIST_CONFIGURACAO_PRODUCAO.md`.

## Riscos restantes

1. **Deploy não executado** — nenhuma validação de rede/TLS/provedores foi feita nesta etapa.
2. **Gunicorn em VPS Linux** — inicialização do processo e `/health/` precisam ser validados no host final.
3. **Integrações reais** — MP, WhatsApp e SMTP seguem desativados até credenciais legítimas;
   nenhum pagamento, estorno ou mensagem real foi testado.
4. **PostgreSQL** — `select_for_update` e as constraints foram validadas por lógica e testes em
   SQLite; recomenda-se repetir o teste de concorrência no banco de produção antes do go-live.
5. **Conta id=3** — e-mail com typo permanece até confirmação da cliente (não é admin legítimo
   confirmado, mas também não há evidência suficiente para exclusão).
6. **Respostas incertas do provedor** — exigem conciliação manual; o sistema bloqueia novas
   tentativas de propósito para evitar estorno duplo.
7. **Observável** — ausência de Sentry/CI/uptime check permanece como P1 da auditoria original.

## Condição final

Nenhum P0 permanece bloqueante **no código**. Os itens 1–3 dos riscos acima são tarefas
obrigatórias do deploy e devem ser concluídas antes de qualquer go-live. **Nenhum deploy foi
executado nesta etapa.**
