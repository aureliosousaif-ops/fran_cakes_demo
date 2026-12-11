# Relatório de validação da migração SQLite → PostgreSQL

**Data:** 23/11/2026  
**Objetivo:** validar tecnicamente a migração do projeto Fran Menezes Doceria de SQLite para
PostgreSQL **sem deploy, sem credenciais reais e sem alterar o banco SQLite original**.

> **Veredito resumido:** a migração de dados e a suíte foram **validadas em PostgreSQL 16.16
> descartável (286/286 testes)**, incluindo concorrência real entre processos, locks
> `select_for_update`, estoque e backup/restauração. **Não há autorização de deploy**: a
> validação ocorreu em Windows com PostgreSQL portátil, não em Ubuntu/Linux com
> systemd/Nginx/TLS. Ver seção 10.

---

## 1. Configuração utilizada

| Item | Valor |
|---|---|
| Host do ensaio | Windows 11, Python 3.13.17 (compatível: >= 3.11) |
| PostgreSQL | **16.16**, binários portáteis EDB extraídos em diretório temporário |
| Cluster | `...\Temp\opencode\pg_ensaio\cluster`, porto **55432**, escuta `127.0.0.1`, UTF8, `locale=C` |
| Autenticação | `trust` **somente no cluster descartável**; role `fran_app_teste` com senha fictícia gerada localmente (jamais usada em produção) |
| Bancos descartáveis | `fran_migracao_teste` (migração/testes) e `fran_restore_teste` (ensaio de restauração) |
| Settings Django | `config.settings.development` + `DATABASE_URL` apontando para o cluster descartável |
| Docker/WSL | Indisponíveis neste ambiente (`docker version` falhou; `wsl -l -q` travou). Por isso foram usados binários portáteis |
| Credenciais reais | **Nenhuma**. O token de pagamento nos mocks é `TEST-APENAS-ENSAIO-NAO-PRODUCAO`; nenhum pagamento/estorno/mensagem real foi executado |

**Comprovação de que a suíte usou PostgreSQL:**

```
VENDOR postgresql
ENGINE django.db.backends.postgresql
NAME fran_migracao_teste
```

> O `config.settings.testing` (SQLite em memória) **não** foi usado neste ensaio.

### Backup antes do ensaio

```
python manage.py backup_db --output-dir ...\pg_ensaio\backup_pre --keep 14
→ fran-20261123-223908.sqlite3.gz + media-20261123-223908.tar.gz + manifest-...json
```

Hash SHA-256 de `db.sqlite3` **antes e depois de todo o ensaio**:
`031de515fbcb1a8a968106c2939134f35e1fb9b925bc8dc58bb5059545c97a94` — **inalterado**.
Nenhuma migration foi aplicada ao SQLite original.

## 2. Versões verificadas

| Pacote | Versão |
|---|---|
| Django | 5.2.19 |
| djangorestframework | 3.18.3 |
| Pillow | 13.0.0 |
| psycopg | 3.3.9 |
| gunicorn | 23.0.0 |
| PostgreSQL (servidor e clientes) | 16.16 |

`pip check`: limpo. Django 5.2 suporta PostgreSQL 14+ e psycopg 3.1.8+ — ambiente compatível.

## 3. Comandos executados (ordem resumida)

```bash
# cluster descartável
initdb -D <cluster> -U fran_ensaio --auth=trust --encoding=UTF8 --locale=C
postgres -D <cluster> -p 55432 -h 127.0.0.1            # encerrado ao final
createuser/createdb → role fran_app_teste (CREATEDB), fran_migracao_teste, fran_restore_teste
ALTER ROLE fran_app_teste SET client_encoding='UTF8';
ALTER ROLE fran_app_teste SET timezone='UTC';

# estrutura
export DATABASE_URL='postgres://<usuario_ensaio>:<senha_ficticia>@127.0.0.1:55432/fran_migracao_teste'
python manage.py check --settings=config.settings.development
python manage.py makemigrations --check --dry-run
python manage.py migrate --settings=config.settings.development
python manage.py showmigrations payments

# dados
unset DATABASE_URL
python manage.py dumpdata --natural-foreign --natural-primary \
  --exclude=contenttypes --exclude=auth.Permission --exclude=sessions.Session \
  --exclude=admin.LogEntry --exclude=payments.RefundRecord -o dados_sqlite.json
export DATABASE_URL=...
python manage.py loaddata dados_sqlite.json
python manage.py sqlsequencereset <apps> > reset.sql
psql -f reset.sql

# validação
python manage.py test --settings=config.settings.development
python manage.py backup_db --output-dir backup_pg --keep 14
psql -d fran_restore_teste -f restore.sql
```

> Os valores `<usuario_ensaio>` / `<senha_ficticia>` são placeholders no documento; a senha
> real do ensaio foi gerada localmente, usada apenas em variáveis de ambiente e não foi
> gravada em arquivo versionado.

## 4. Migrations aplicadas

Antes do ensaio, o PostgreSQL vazio recebeu **65 migrations**, incluindo:

```
payments.0001_initial ... OK
payments.0002_paymenttransaction_refund_references_and_more ... OK
payments.0003_refundrecord ... OK          ← confirmada explicitamente ([X] no showmigrations)
```

Após a correção das divergências de ordenação (seção 8), foram aplicadas mais duas:

```
marketing.0008_alter_testimonial_options ... OK
whatsapp.0003_alter_conversation_options ... OK
```

**Total no PostgreSQL ao final: 67 migrations**; `makemigrations --check --dry-run` →
*No changes detected*; `check` → 0 issues.

**Banco SQLite original:** permanece com **64 migrations** (`payments.0003_refundrecord` e
as duas novas não foram aplicadas lá, por regra). Isso é intencional e documentado.

## 5. Contagens antes e depois

Dump lógico do SQLite: **104 objetos em 17 modelos**. Carga no PostgreSQL e comparação
modelo a modelo:

| Modelo | SQLite | PostgreSQL | Status |
|---|---:|---:|---|
| accounts.consent | 2 | 2 | OK |
| accounts.loyaltyaccount | 1 | 1 | OK |
| accounts.reward | 1 | 1 | OK |
| ai_lab.labconversation | 1 | 1 | OK |
| ai_lab.labmessage | 2 | 2 | OK |
| ai_lab.labtoolcall | 1 | 1 | OK |
| auth.group | 5 | 5 | OK |
| catalog.category | 7 | 7 | OK |
| core.auditlog | 43 | 43 | OK |
| core.user | 3 | 3 | OK |
| customers.customer | 1 | 1 | OK |
| finance.financesettings | 1 | 1 | OK |
| marketing.gallerycategory | 4 | 4 | OK |
| marketing.galleryimage | 28 | 28 | OK |
| orders.shippingconfig | 1 | 1 | OK |
| website.homecontent | 1 | 1 | OK |
| website.legalpage | 2 | 2 | OK |
| **TOTAL** | **104** | **104** | **OK** |

**Chaves estrangeiras:** 74 constraints `FOREIGN KEY` presentes no esquema `public`.
Relações verificadas: `AuditLog.user → User` 3/3, `Customer.user → User` 1/1,
`GalleryImage.category` 28/28, `LabMessage.conversation` 2/2.
Sequências corrigidas com `sqlsequencereset` aplicado via `psql -f`.

## 6. Testes aprovados e reprovados

| Execução | Engine | Resultado | Observação |
|---|---|---|---|
| 1ª suíte completa | PostgreSQL | **FALHOU** — 2 errors | `FileNotFoundError: pg_dump` — binário portátil fora do PATH |
| 2ª suíte completa | PostgreSQL + `pg_dump` no PATH | **FALHOU** — 1 failure, 1 error | Testes de backup acoplados ao engine SQLite |
| Testes de backup isolados (após correção) | PostgreSQL | **3/3 OK** | |
| **Suíte final** | **PostgreSQL** | **286/286 OK** (107 s) | `test_...` criou `test_fran_migracao_teste` |
| **Suíte final** | SQLite (config original) | **286/286 OK** (6 s) | Confirma que as correções não regrediram |
| `check`, `makemigrations --check` | PostgreSQL | Limpos | |

As duas falhas intermediárias foram **corrigidas nos testes** (não removidas nem ignoradas):

- `apps/core/tests_backup.py` — o override de `DATABASES` agora força explicitamente
  `ENGINE=django.db.backends.sqlite3` e mantém `backup_db` **e** `restore_db` dentro do mesmo
  bloco, porque este ensaio testa deliberadamente o ramo SQLite do backup.
- `apps/core/tests_security.py::BackupCommandTests` — passou a procurar `fran-*.gz` em vez de
  apenas `fran-*.sqlite3.gz`, validando o cabeçalho conforme a extensão (`.sql.gz` no PostgreSQL).
- O segundo teste de `tests_backup.py` agora usa um gzip fictício real em vez de depender de um
  arquivo inexistente, para exercitar de fato a guarda de sobrescrita.

> Erros como `duplicate key ... uniq_pending_refund_per_transaction` aparecem no log do
> PostgreSQL durante os testes: são **testes negativos intencionais** de concorrência/idempotência.

## 7. Concorrência de estornos (processos reais + mocks)

Script descartável com `multiprocessing` (`spawn`), `Barrier(2)` e contador compartilhado:
dois processos chamaram `refund_payment` **simultaneamente** com a mesma referência; `_api`
foi substituído por mock (nenhum estorno real).

```
pagamento 1 valor 120.00
chamadas a _api: 1
resultados: [(1, 'approved', '0.00'), (1, 'refunded', '120.00')]
refund records: [('REF-CONC-...', 'success', Decimal('120.00'))]
valor estornado: 120.00  status: refunded
RESULTADO: OK — dois processos, um único estorno
```

**`select_for_update()` em transação real:** duas conexões psycopg independentes.

```
linha bloqueada pela conexão A: 1
conexão B: LockNotAvailable — lock real confirmado
conexão B após rollback da A: acesso liberado
RESULTADO: OK
```

Conclusão: o `UniqueConstraint(transaction, status='pending')` e o lock de linha impedem
dois reembolsos, mesmo entre processos distintos — o que **não** era comprovável no SQLite
(onde `select_for_update()` é no-op).

## 8. Transações, reservas de estoque e reversões

Ensaio com `Ingredient`, `Recipe`, `RecipeIngredient`, `Product`, `Order` e `OrderItem`
descartáveis no PostgreSQL:

```
reserva 1: 1        reserva 2 (idempotente): 0     qtd reservada: 2.000
consumo 1: 1        consumo 2 (idempotente): 0     estoque: 8.000
reversão 1: 1       reversão 2 (idempotente): 0    estoque: 10.000
estado da reserva: reversed | movimentações: 3
RESULTADO: OK — reserva/consumo/reversão idempotentes no PostgreSQL
```

## 9. Backup e restauração PostgreSQL

```
backup_db → fran-20261123-225932.sql.gz (26.339 B)
          + media-20261123-225932.tar.gz (7.562.290 B)
          + manifest-20261123-225932.json
SHA-256 do manifesto == SHA-256 real do arquivo: 8f5a6f...fec882f
restauração em fran_restore_teste via psql -v ON_ERROR_STOP=1
```

Contagens origem × restaurado (idênticas): `core.User 3`, `customers.Customer 1`,
`core.AuditLog 44`, `orders.Order 2`, `payments.PaymentTransaction 1`,
`payments.RefundRecord 1`, `inventory.Ingredient 1`, `inventory.Recipe 1`,
`inventory.StockMovement 3`, `inventory.StockReservation 1`, `django_migrations 65`
(naquele instante, antes das duas migrations de ordenação).

## 10. Consultas e ordenações com comportamento diferente

Teste comparativo no PostgreSQL confirmou **duas divergências reais** já apontadas como P1
na auditoria:

| Modelo | Antes | Depois |
|---|---|---|
| `whatsapp.Conversation` (`-last_message_at`) | Conversa **sem** mensagem (NULL) aparecia primeiro em DESC | `F(...).desc(nulls_last=True)` |
| `marketing.Testimonial` (`-date`) | Depoimento **sem** data aparecia primeiro em DESC | `F(...).desc(nulls_last=True)` |

Após aplicar as duas migrations, o mesmo script reportou
`DIVERGÊNCIAS ENCONTRADAS: nenhuma`.

Outras verificações: `name__icontains` com acento/caixa → OK; JSONField com acentos →
round-trip OK; `Decimal` via `Sum` → `19.99` exato. Nenhum SQL cru, `ROWID`, `PRAGMA` ou
`strftime` no código de produção.

## 11. Problemas encontrados e correções necessárias

| # | Problema | Correção aplicada / necessária |
|---|---|---|
| 1 | `dumpdata` do SQLite falha: `no such table: payments_refundrecord` (a migration 0003 não foi aplicada ao original, por regra) | **Corrigido no procedimento**: acrescentar `--exclude=payments.RefundRecord` (zero registros no SQLite). Guia atualizado |
| 2 | No Windows, escrita do fixture falha com `cp1252` (emoji em conteúdo) | Usar `PYTHONUTF8=1` no ensaio local; em Linux (UTF-8) não é necessário. Documentado no guia |
| 3 | `backup_db` exige `pg_dump` no PATH (documentado nos requisitos) | Garantir `postgresql-client` instalado; no ensaio, binário portátil foi adicionado ao PATH |
| 4 | Dois testes de backup só funcionavam com SQLite | **Corrigido** em `apps/core/tests_backup.py` e `apps/core/tests_security.py` |
| 5 | Ordenação DESC com NULL divergia entre SQLite e PostgreSQL | **Corrigido** em `apps/whatsapp/models.py` e `apps/marketing/models.py`, com migrations `whatsapp.0003` e `marketing.0008` |
| 6 | Ambiente Windows não valida Gunicorn/systemd/Nginx/TLS | **Pendente**: repetir Fases 7–9 do guia em Ubuntu LTS |

**Arquivos alterados nesta etapa:**
`apps/core/tests_backup.py`, `apps/core/tests_security.py`, `apps/whatsapp/models.py`,
`apps/marketing/models.py`, `apps/whatsapp/migrations/0003_alter_conversation_options.py`,
`apps/marketing/migrations/0008_alter_testimonial_options.py`,
`docs/GUIA_IMPLANTACAO_VPS.md`, `docs/AUDITORIA_PRE_PRODUCAO.md` (atualização de status).

## 12. Veredito final

**Migração SQLite → PostgreSQL: TECNICAMENTE VALIDADA.** Evidências: 65 migrations aplicadas
em banco vazio (incluindo `payments.0003`), 104/104 registros migrados com FKs íntegras,
286/286 testes aprovados no PostgreSQL, lock real confirmado, dois processos gerando um único
estorno, estoque idempotente e backup/restauração com checksum e contagens idênticas.
Suíte SQLite também permaneceu 286/286; `db.sqlite3` com hash inalterado.

**Não aprovar deploy nesta etapa.** Permanece pendente a validação em **Ubuntu LTS real** de:
instalação de pacotes, Gunicorn via systemd, Nginx + Certbot/HTTPS, `collectstatic` com
manifesto, mídia persistente, blueprint de backup em cron e credenciais legítimas (SECRET_KEY,
DATABASE_URL de produção, Mercado Pago, WhatsApp, SMTP, domínio/DNS). Nenhum deploy,
pagamento, estorno ou mensagem real foi executado.
