# Guia de implantação em VPS — Fran Menezes Doceria

**Data:** 23/11/2026  
**Finalidade:** preparar o ambiente de hospedagem (Ubuntu LTS + PostgreSQL + Gunicorn +
Nginx) **sem executar deploy**.

> **ESTADO: PREPARAÇÃO, NÃO IMPLANTAÇÃO.** Nenhum comando abaixo foi executado em servidor,
> nenhum domínio/DNS foi configurado e nenhuma credencial real foi fornecida. O ambiente
> **não deve ser considerado pronto** enquanto os testes reais no Linux não forem executados
> e registrados. Todo valor entre `<...>` é placeholder e deve ser substituído por decisão
> humana — nunca usar literalmente.

Documentos relacionados: `docs/DEPLOY.md` (procedimento resumido),
`docs/CHECKLIST_CONFIGURACAO_PRODUCAO.md` (credenciais),
`docs/REQUISITOS_VPS.md` (dimensionamento),
`docs/RELATORIO_CORRECOES_P0.md` (estado do código),
`docs/RELATORIO_MIGRACAO_POSTGRESQL.md` (validação do banco),
`docs/RELATORIO_STAGING_LINUX.md` (estado do ensaio Linux),
`deploy/` (unidades systemd, template Nginx, timer de backup e scripts reproduzíveis).

---

## 1. Compatibilidade verificada

Fonte: metadados dos pacotes instalados localmente e documentação oficial consultada em
23/11/2026 (Django 5.2 FAQ de instalação e notas de bancos; ciclo de releases Ubuntu).

| Item | Evidência | Conclusão |
|---|---|---|
| Python | Django 5.2.19 declara `>=3.10`; DRF 3.18.3 `>=3.10`; **Pillow 13.0.0 `>=3.11`**; **django-filter 26.2 `>=3.11`**; psycopg 3.3.9 `>=3.10` | **Mínimo efetivo: Python 3.11**. Recomendado: **3.12**. Ubuntu 22.04 (Python 3.10) **não atende aos pins atuais** |
| Django ↔ Python | Django 5.2 suporta 3.10, 3.11, 3.12, 3.13 e 3.14 (3.14 a partir de 5.2.8) | 5.2.19 atende 3.11–3.14 |
| Sistema operacional | Ubuntu 24.04 LTS (suporte padrão até mai/2029) e 26.04 LTS (até mai/2031) | **Recomendar 24.04 LTS** (Python 3.12). 26.04 LTS é alternativa após conferir `python3 --version` na host |
| PostgreSQL | Django 5.2 suporta **PostgreSQL 14+**; exige psycopg 3.1.8+ (projeto fixa `>=3.2,<4.0`) | **Mínimo: 14**. Recomendado: 16 (padrão do Ubuntu 24.04) |
| Gunicorn | 23.0.0 declara Python `>=3.7`; exige `fcntl` (indisponível no Windows) | Executar **somente em Linux** |
| WhiteNoise | 6.12.0, `>=3.10`; exige `collectstatic` antes de iniciar a app (`CompressedManifestStaticFilesStorage`) | Ordem obrigatória: coletar estáticos → iniciar Gunicorn |
| SQLite em produção | Django documenta que `select_for_update()` **não tem efeito** no SQLite e que travamentos são esperados sob concorrência | **Não usar SQLite em produção**; migração para PostgreSQL é obrigatória e **ainda não foi validada** |

**Compatibilidade com PostgreSQL comprovada em 23/11/2026** com PostgreSQL 16.16 descartável:
286/286 testes OK no PostgreSQL, migração de dados idêntica e locks reais — ver
`docs/RELATORIO_MIGRACAO_POSTGRESQL.md`. **A compatibilidade com Linux ainda não foi
comprovada**: a instalação de pacotes, Gunicorn/systemd, Nginx e TLS dependem da VPS Ubuntu.

---

## 2. Ordem de execução (resumo)

| Fase | Objetivo | Portão de verificação |
|---|---|---|
| 0 | Decisões humanas (domínio, credenciais, dados) | Todas as decisões registradas |
| 1 | Sistema base e pacotes | `python3 --version`, `psql --version`, `nginx -v` |
| 2 | Usuário, diretórios, permissões, código | `namei -l /var/www/fran/media`, `git status` |
| 3 | venv e dependências | `pip check`, `pip-audit`, `python -c "import django"` |
| 4 | PostgreSQL | `pg_isready`, conexão com role da app |
| 5 | `.env` seguro | `git check-ignore -v .env`, `stat .env` |
| 6 | Migração e testes (SQLite → PG em **staging**) | 286/286 testes no PostgreSQL |
| 7 | Estáticos | `collectstatic --noinput` sem erro de manifesto |
| 8 | Gunicorn + systemd | `--check-config`, `systemctl status`, `/health/` 200 |
| 9 | Nginx + HTTPS | `nginx -t`, `certbot renew --dry-run`, HTTPS externo |
| 10 | Mídia persistente | upload de teste gravado em disco/volume |
| 11 | Backup e restauração | ensaio de restore em banco separado |
| 12 | Monitoramento | healthcheck e logs verificados |
| 13 | Aceite | todos os portões assinados; **a decisão final de go-live é humana** |

---

## 3. Fase 0 — decisões que só uma pessoa pode tomar

Antes de qualquer comando, registar por escrito:

1. **Domínio real** (A/AAAA apontando para o IP da VPS) e se haverá `www`. Não inventar DNS.
2. **Credenciais reais** de: SECRET_KEY, PostgreSQL, Mercado Pago, WhatsApp Cloud API, SMTP,
   contatos oficiais da marca. Ver `docs/CHECKLIST_CONFIGURACAO_PRODUCAO.md`.
3. **Dados a migrar** do SQLite atual: quais registros seguem para o PostgreSQL? Situação
   constatada após a limpeza P0-7: 3 usuários, 1 cliente, 43 eventos de auditoria, 53 sessões,
   nenhum produto/pedido/pagamento/lançamento financeiro. **Não assumir que é tudo** —
   conferir na Fase 6. Decidir se sessões antigas devem ser descartadas (recomendado sim) e se
   o histórico de auditoria será migrado ou arquivado em JSON.
4. **Conta `aureliosouusaif@gmail.com` (id=3)** — typo nunca confirmado pela cliente.
   Não excluir sem confirmação (P0-7).
5. **Política de backup**: diretório, retenção (padrão 14 dias) e cópia **fora da VPS**.
6. **Dimensionamento do Gunicorn** (`WEB_CONCURRENCY`/`WEB_THREADS`) e se haverá Redis
   (`USE_REDIS_CACHE`). Atenção: o pacote `redis` **não está** em `requirements.txt`;
   manter `USE_REDIS_CACHE=False` até ele ser adicionado e testado.
7. **Aprovação de go-live** — este guia não concede autorização para publicar.

---

## 4. Fase 1 — sistema operacional e pacotes

```bash
# conferir versão do sistema e do Python antes de instalar qualquer coisa
. /etc/os-release && echo "$PRETTY_NAME"
python3 --version          # precisa ser >= 3.11; recomendado 3.12

sudo apt update
sudo apt upgrade -y
sudo apt install -y \
  python3 python3-venv python3-dev build-essential \
  git curl unzip rsync logrotate ca-certificates \
  postgresql postgresql-client nginx certbot python3-certbot-nginx

python3 --version
psql --version             # PostgreSQL 14+ (recomendado 16)
nginx -v
```

**Verificação:** as três versões impressas conferem com a tabela da seção 1. Se aparecer
Python 3.10 (Ubuntu 22.04), **parar**: atualizar o sistema ou revisar os pins de
`Pillow`/`django-filter` com o time de desenvolvimento.

**Firewall (se aplicável):** liberar apenas SSH, HTTP e HTTPS.

```bash
sudo ufw status
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
```

> O porto 8000 (Gunicorn) **não** deve ser exposto publicamente. Ele escuta em
> `127.0.0.1:8000` por padrão.

---

## 5. Fase 2 — usuário, diretórios, permissões e código

```bash
sudo useradd -r -s /usr/sbin/nologin -d /var/www/fran -m www-data 2>/dev/null || true

sudo mkdir -p /var/www/fran/{logs,media,staticfiles,backups}
sudo mkdir -p /var/backups/fran

# código: substituir pelo remote real; nunca versionar .env, media/ ou logs/
sudo git clone <URL_DO_REPOSITORIO> /var/www/fran

sudo chown -R www-data:www-data /var/www/fran
sudo chmod 750 /var/www/fran
sudo chmod 750 /var/www/fran/{logs,media,backups}
sudo chmod 755 /var/www/fran/staticfiles
sudo chmod 700 /var/backups/fran
sudo chown www-data:www-data /var/backups/fran
```

**Verificação de permissões:**

```bash
namei -l /var/www/fran/media
namei -l /var/www/fran/logs
namei -l /var/backups/fran
cd /var/www/fran && git status --short && git check-ignore -v .env
```

**Regras:**
- `www-data` precisa de **escrita** em `logs/` e `media/` e de **leitura** em `staticfiles/`.
- `media/` é dado do negócio: nunca versionar, nunca apagar, sempre incluir no backup.
- Se `media/` for um volume separado, montá-lo em `/var/www/fran/media` **antes** do
  `chown` e registrar a entrada no `/etc/fstab`. Ajustar owner após a montagem.

---

## 6. Fase 3 — Python, venv e dependências

```bash
cd /var/www/fran
sudo -u www-data python3 -m venv .venv
sudo -u www-data .venv/bin/python -m pip install --upgrade pip setuptools wheel
sudo -u www-data .venv/bin/pip install -r requirements.txt

sudo -u www-data .venv/bin/pip check
sudo -u www-data .venv/bin/python -c \
  "import django, rest_framework, PIL, gunicorn, psycopg; \
   print(django.get_version(), rest_framework.VERSION, PIL.__version__, gunicorn.__version__, psycopg.__version__)"
```

Opcional (recomendado em staging):

```bash
sudo -u www-data .venv/bin/pip install pip-audit
sudo -u www-data .venv/bin/pip-audit --progress-spinner off
```

**Portão:** `pip check` limpo, `pip-audit` sem vulnerabilidades conhecidas e as versões
impressas conferem com a seção 1. O CSS compilado (`static/dist/app.css`) já está versionado;
`npm install && npm run build:css` só é necessário se houver alteração de tokens/componentes.

---

## 7. Fase 4 — PostgreSQL

```bash
sudo systemctl enable --now postgresql
sudo pg_isready

# criar role com senha digitada interativamente (não vai para o histórico do shell)
sudo -u postgres createuser --pwprompt fran_app

# banco de produção (vazio) e banco de staging descartável
sudo -u postgres createdb -O fran_app -E UTF8 fran_menezes
sudo -u postgres createdb -O fran_app -E UTF8 fran_menezes_staging

# ajustes recomendados pelo Django (encoding/UTC evitam queries por conexão)
sudo -u postgres psql -c "ALTER ROLE fran_app SET client_encoding = 'UTF8';"
sudo -u postgres psql -c "ALTER ROLE fran_app SET timezone = 'UTC';"
```

**Somente no ambiente de staging:** o role precisa de `CREATEDB` para o Django criar o
banco de testes (`test_...`).

```bash
sudo -u postgres psql -c "ALTER ROLE fran_app CREATEDB;"
# após os testes: sudo -u postgres psql -c "ALTER ROLE fran_app NOCREATEDB;"
```

**Verificação de acesso local:**

```bash
PGPASSWORD='<SENHA_BD>' psql -h 127.0.0.1 -U fran_app -d fran_menezes_staging -c 'SELECT version();'
```

> Evite deixar a senha no histórico: use um gerenciador de segredos, `read -s` ou um
> `.pgpass` com modo `0600`. O valor acima é **placeholder**, não credencial real.

**Conexões:** o projeto usa `conn_max_age=600` quando `DATABASE_URL` existe. Cada thread do
Gunicorn pode manter uma conexão; dimensionar `max_connections` do PostgreSQL para pelo
menos `WEB_CONCURRENCY × WEB_THREADS + margem` (padrão 3×2 = 6 + margem). O padrão 100 é
suficiente para o dimensionamento inicial.

---

## 8. Fase 5 — variáveis de ambiente sem segredos versionados

```bash
cd /var/www/fran
sudo -u www-data cp .env.example .env
sudo -u www-data chmod 640 .env
sudo chown root:www-data .env
```

Preencher `.env` **no servidor**, com valores reais obtidos das fontes corretas. Gerar a
chave Django fora do código:

```bash
sudo -u www-data .venv/bin/python -c \
  "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Variáveis obrigatórias e seus significados (detalhes no checklist):

| Variável | Observação |
|---|---|
| `SECRET_KEY` | Gerada acima; nunca em documento, log ou repositório |
| `DJANGO_DEBUG=False` | Produção também força `DEBUG=False` em código |
| `ALLOWED_HOSTS` | Apenas os domínios reais, sem esquema/porta |
| `SITE_URL` | URL canônica HTTPS, sem barra final |
| `DATABASE_URL` | `postgres://<USUARIO_BD>:<SENHA_BD>@127.0.0.1:5432/<BANCO>` |
| `TRUSTED_PROXY_IPS=127.0.0.1` | IP do Nginx local |
| `TRUST_X_FORWARDED_FOR=False` | Correto com Nginx local (ver nota abaixo) |
| `SECURE_SSL_REDIRECT=True` | Ativar **somente** após HTTPS funcionando |
| `BACKUP_DIR=/var/backups/fran` | Volume com espaço e retenção |

> **Importante (X-Forwarded-For):** o Gunicorn, com `forwarded_allow_ips=127.0.0.1`, já
> reescreve `REMOTE_ADDR` usando o `X-Forwarded-For` enviado pelo Nginx local. Por isso o
> Django deve manter `TRUST_X_FORWARDED_FOR=False`: o IP do cliente já chega em `REMOTE_ADDR`.
> Se o Nginx estiver em **outra máquina**, configurar `TRUSTED_PROXY_IPS` com esse IP e
> avaliar `TRUST_X_FORWARDED_FOR=True`. Nunca aceitar o cabeçalho vindo direto do cliente.

**Formato do `.env` para o systemd:** uma variável por linha, `CHAVE=valor`, sem `export`,
sem comentários depois do valor e sem valores multilinha. O `python-dotenv` carrega o mesmo
arquivo quando os comandos `manage.py` rodam.

**Portão:**

```bash
cd /var/www/fran
git check-ignore -v .env        # precisa mostrar a regra do .gitignore
stat -c '%a %U:%G %n' .env      # 640 root:www-data
grep -c '^SECRET_KEY=.\+' .env  # 1 (sem imprimir o valor)
```

> Nunca usar `set -x`, `cat .env` em canal compartilhado ou colar segredos em tickets.

---

## 9. Fase 6 — migração SQLite → PostgreSQL e testes (NÃO VALIDADA AINDA)

> **A migração de dados ainda não foi validada.** O SQLite local foi preservado e não deve
> ser apagado nem reutilizado em produção. Executar primeiro em `fran_menezes_staging`.

### 9.1 Estrutura e checagens básicas no banco vazio de staging

```bash
cd /var/www/fran
export DATABASE_URL='postgres://<USUARIO_BD>:<SENHA_BD>@127.0.0.1:5432/fran_menezes_staging'

sudo -u www-data env DATABASE_URL="$DATABASE_URL" .venv/bin/python manage.py check --settings=config.settings.development
sudo -u www-data env DATABASE_URL="$DATABASE_URL" .venv/bin/python manage.py makemigrations --check --dry-run
sudo -u www-data env DATABASE_URL="$DATABASE_URL" .venv/bin/python manage.py migrate --settings=config.settings.development
sudo -u www-data env DATABASE_URL="$DATABASE_URL" .venv/bin/python manage.py showmigrations
```

**Portão:** `check` sem erros, `makemigrations --check` sem mudanças, todas as migrations
aplicadas. **Situação real do SQLite local:** 64 migrations aplicadas; `payments.0003_refundrecord`
e as migrations `marketing.0008` / `whatsapp.0003` (Etapa 6) **não** foram aplicadas nele, para
respeitar a regra de não alterar o banco atual. Em staging/produção o `migrate` acima aplicará
as **67**. Não apagar o SQLite para "corrigir" essa diferença.

### 9.2 Exportar do SQLite local e importar no staging

```bash
# 1) inventário ANTES de migrar — conferir com a decisão humana da Fase 0
cd /var/www/fran
unset DATABASE_URL
sudo -u www-data .venv/bin/python manage.py shell -c "
from apps.core.models import User, AuditLog
from apps.customers.models import Customer
from apps.orders.models import Order
from apps.payments.models import PaymentTransaction
print('users', User.objects.count(), 'clientes', Customer.objects.count(),
      'pedidos', Order.objects.count(), 'pagamentos', PaymentTransaction.objects.count(),
      'auditoria', AuditLog.objects.count())"

# 2) dump lógico do SQLite (sem contenttypes/permissões/sessões)
sudo -u www-data .venv/bin/python manage.py dumpdata \
  --natural-foreign --natural-primary \
  --exclude=contenttypes --exclude=auth.Permission --exclude=sessions.Session \
  --exclude=admin.LogEntry --exclude=payments.RefundRecord \
  -o /tmp/fran_dados_sqlite.json

# 3) carga no PostgreSQL de staging
export DATABASE_URL='postgres://<USUARIO_BD>:<SENHA_BD>@127.0.0.1:5432/fran_menezes_staging'
sudo -u www-data env DATABASE_URL="$DATABASE_URL" .venv/bin/python manage.py loaddata /tmp/fran_dados_sqlite.json

# 4) reindexar sequências (loaddata com PKs explícitos não atualiza identity columns)
sudo -u www-data env DATABASE_URL="$DATABASE_URL" .venv/bin/python manage.py sqlsequencereset \
  core accounts website catalog inventory orders customers finance production payments \
  whatsapp marketing admin_panel ai_lab > /tmp/fran_reset_sequences.sql
PGPASSWORD='<SENHA_BD>' psql -h 127.0.0.1 -U fran_app -d fran_menezes_staging \
  -v ON_ERROR_STOP=1 -f /tmp/fran_reset_sequences.sql
```

> Ajustar a lista de apps do `sqlsequencereset` se o inventário mostrar modelos fora dela.
> **`--exclude=payments.RefundRecord` é obrigatório:** o banco SQLite original está na
> migration 64 e não tem a tabela criada pela `payments.0003`; sem esse exclude o `dumpdata`
> falha com `no such table` (achado confirmado no ensaio). Como não há registros de estorno
> no SQLite, nada é perdido. Em Windows, usar `PYTHONUTF8=1` para o fixture com acentos;
> em Linux (UTF-8 padrão) não é necessário.
> O dump acima **exclui sessões** por decisão recomendada; se a cliente quiser mantê-las,
> refazer sem `--exclude=sessions.Session`. Nunca apagar o `db.sqlite3` original.

### 9.3 Suíte completa sobre PostgreSQL

```bash
cd /var/www/fran
export DATABASE_URL='postgres://<USUARIO_BD>:<SENHA_BD>@127.0.0.1:5432/fran_menezes_staging'

# O Django cria um banco descartável test_fran_menezes_staging; exige CREATEDB (Fase 4).
sudo -u www-data env DATABASE_URL="$DATABASE_URL" \
  .venv/bin/python manage.py test --settings=config.settings.development
```

**Portão obrigatório:** **286/286 testes OK**. O `pg_dump` precisa estar no PATH (pacote
`postgresql-client`). Atenção especial:

- `apps.payments.tests_refund_concurrency` — no PostgreSQL o `select_for_update()` realmente
  bloqueia linhas (no SQLite era no-op). É o teste mais importante da migração.
- `apps.core.tests_backup` — usa SQLite próprio em temp; deve continuar passando.
- `apps.core.tests_rbac_api`, `apps.admin_panel` (rate limit), upload/imagem.

Opcional (mais próximo de produção, **após** o `collectstatic` da Fase 7): repetir com
`--settings=config.settings.production`, `SECURE_SSL_REDIRECT=False` e
`ALLOWED_HOSTS=testserver,localhost,127.0.0.1`. O armazenamento de estáticos com manifesto
exige `staticfiles/staticfiles.json` presente.

### 9.4 Validação de dados e integridade

```bash
PGPASSWORD='<SENHA_BD>' psql -h 127.0.0.1 -U fran_app -d fran_menezes_staging -c \
  "SELECT count(*) FROM core_user; SELECT count(*) FROM core_auditlog;"
```

Comparar com o inventário do item 9.2. Conferir também sequences (inserir um registro de
teste em staging e verificar se o PK não colide). **Somente após todos os portões**, trocar
`DATABASE_URL` para o banco de produção — ainda assim, isso é decisão de deploy, não deste guia.

**Rollback desta fase:** descartar `fran_menezes_staging` (`DROP DATABASE`) e manter o
SQLite intacto. Nenhuma alteração foi feita no banco original.

---

## 10. Fase 7 — arquivos estáticos

```bash
cd /var/www/fran
sudo -u www-data env DATABASE_URL="$DATABASE_URL" \
  .venv/bin/python manage.py collectstatic --noinput --clear
find staticfiles -name staticfiles.json -o -name '*.gz' | head
sudo chown -R www-data:www-data staticfiles
```

**Portão:** `staticfiles/staticfiles.json` existe e não houve erro de "missing manifest".
O WhiteNoise (`CompressedManifestStaticFilesStorage`) exige esse manifesto antes de
iniciar a aplicação. O Nginx também serve `/static/` diretamente do mesmo diretório.

---

## 11. Fase 8 — Gunicorn e systemd

```bash
cd /var/www/fran
sudo -u www-data .venv/bin/gunicorn --config config/gunicorn_conf.py --check-config
sudo mkdir -p /etc/systemd/system
```

Arquivo `/etc/systemd/system/fran.service` (conteúdo abaixo, sem segredos):

```ini
[Unit]
Description=Fran Menezes Doceria (Gunicorn)
After=network.target postgresql.service

[Service]
Type=simple
User=www-data
Group=www-data
WorkingDirectory=/var/www/fran
UMask=0027
EnvironmentFile=/var/www/fran/.env
Environment="DJANGO_SETTINGS_MODULE=config.settings.production"
ExecStartPre=/var/www/fran/.venv/bin/gunicorn --config config/gunicorn_conf.py --check-config
ExecStart=/var/www/fran/.venv/bin/gunicorn --config config/gunicorn_conf.py config.wsgi:application
ExecReload=/bin/kill -s HUP $MAINPID
KillMode=mixed
TimeoutStopSec=90
Restart=always
RestartSec=3
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable fran
sudo systemctl start fran
sudo systemctl status fran --no-pager
curl -i http://127.0.0.1:8000/health/     # 200 {"status":"ok","db":"up"}
sudo journalctl -u fran -n 50 --no-pager
```

**Portão:** serviço ativo, healthcheck 200 e nenhum `Traceback` no journal. Se o
healthcheck responder 503, o banco configurado em `DATABASE_URL` está inalcançável —
conferir role, senha, `pg_hba.conf` e `pg_isready`.

---

## 12. Fase 9 — Nginx e HTTPS

Arquivo `/etc/nginx/sites-available/fran` — `<DOMINIO_REAL>` é placeholder:

```nginx
server {
    listen 80;
    server_name <DOMINIO_REAL> www.<DOMINIO_REAL>;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name <DOMINIO_REAL> www.<DOMINIO_REAL>;

    ssl_certificate     /etc/letsencrypt/live/<DOMINIO_REAL>/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/<DOMINIO_REAL>/privkey.pem;

    # manter >= MAX_UPLOAD_MB (padrão 8 MB), com folga para multipart
    client_max_body_size 12M;

    location /static/ { alias /var/www/fran/staticfiles/; }
    location /media/  { alias /var/www/fran/media/; }

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 130s;   # ligeiramente acima do GUNICORN_TIMEOUT (120)
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/fran /etc/nginx/sites-enabled/fran
sudo nginx -t
sudo systemctl reload nginx

# domínioreal deve estar apontando para esta VPS antes deste comando
sudo certbot --nginx -d <DOMINIO_REAL> -d www.<DOMINIO_REAL>
sudo certbot renew --dry-run
```

**Portões:**

```bash
curl -I http://127.0.0.1:8000/health/       # direto no Gunicorn
curl -I https://<DOMINIO_REAL>/health/      # through Nginx, 200 via HTTPS
sudo certbot certificates
```

> O `SECURE_SSL_REDIRECT=True` do Django depende de `X-Forwarded-Proto: https` vindo do
> Nginx. Ativar o redirect **somente** depois que o HTTPS externo estiver funcionando;
> caso contrário há risco de loop de redirecionamento.

**Dependência humana:** DNS real, emissão do certificado e decisão sobre `www`. Nada disso
foi feito nesta etapa.

---

## 13. Fase 10 — mídia persistente

```bash
# Se houver volume dedicado: montar em /var/www/fran/media e ajustar fstab ANTES do chown
sudo findmnt -T /var/www/fran/media

sudo chown -R www-data:www-data /var/www/fran/media
sudo chmod 750 /var/www/fran/media
```

Teste controlado (sem dados reais):

```bash
# enviar uma imagem pequena e fictícia pelo painel em staging e conferir:
sudo find /var/www/fran/media -type f -printf '%p %s bytes\n' | head
curl -I https://<DOMINIO_REAL>/media/<ARQUIVO_DE_TESTE>
```

**Portão:** o arquivo existe em disco, é servido pelo Nginx com `200` e continua presente
após `systemctl restart fran`. Confirmar que o diretório está incluído no backup (Fase 11).

---

## 14. Fase 11 — backup automático e restauração

O comando `backup_db` usa `pg_dump` (precisa do `postgresql-client`) e empacota `media/`
por padrão. Grava `manifest-<stamp>.json` com SHA-256, `backup.log` e aplica retenção.

```bash
cd /var/www/fran
sudo -u www-data env DATABASE_URL="$DATABASE_URL" \
  .venv/bin/python manage.py backup_db \
    --output-dir /var/backups/fran --keep 14
```

Agendamento via cron (PATH explícito porque o cron não herda o ambiente):

```cron
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
0 3 * * * cd /var/www/fran && /usr/bin/flock -n /tmp/fran-backup.lock .venv/bin/python manage.py backup_db --output-dir /var/backups/fran --keep 14 >> /var/backups/fran/cron.log 2>&1
*/5 * * * * /usr/bin/curl -fsS http://127.0.0.1:8000/health/ >/dev/null || /usr/bin/logger -t fran-health "healthcheck falhou"
```

Instalar: `sudo crontab -u www-data -e` (ou arquivo em `/etc/cron.d/fran` com o campo de
usuário). **Portão:** após 24 h, existem `fran-*.sql.gz`, `media-*.tar.gz`,
`manifest-*.json` e entradas em `backup.log`.

### Restauração — PostgreSQL

> O comando `restore_db` do projeto foi projetado para o **ensaio em SQLite**; ele **não**
> restaura um `.sql.gz` do `pg_dump`. Em PostgreSQL, usar `psql` diretamente, sempre em um
> **banco novo**, nunca sobre o banco em produção.

```bash
# 1) banco separado para o ensaio
sudo -u postgres createdb -O fran_app -E UTF8 fran_restore_test

# 2) restaurar com senha digitada interativamente (sem senha na linha de comando)
gunzip -c /var/backups/fran/fran-<STAMP>.sql.gz | \
  psql -h 127.0.0.1 -U fran_app -d fran_restore_test -v ON_ERROR_STOP=1

# 3) mídia em diretório isolado
mkdir -p /tmp/ensaio-media
tar -xzf /var/backups/fran/media-<STAMP>.tar.gz -C /tmp/ensaio-media

# 4) validar contagens e integridade lógica com o manifesto
sha256sum /var/backups/fran/fran-<STAMP>.sql.gz
cat /var/backups/fran/manifest-<STAMP>.json
PGPASSWORD='<SENHA_BD>' psql -h 127.0.0.1 -U fran_app -d fran_restore_test -c \
  "SELECT count(*) FROM core_user;"
```

**Rollback de produção:** parar o Gunicorn → apontar `DATABASE_URL` para o último backup
restaurado em banco separado (ou restaurar o backup anterior em janela de manutenção) →
restaurar `media/` do `media-*.tar.gz` → reiniciar e repetir healthcheck. **Não usar
`--clean` diretamente no banco de produção sem janela aprovada.**

Cópia fora da VPS (decisão humana): `rsync` diário para outro host ou object storage, com
criptografia em repouso. A retenção local de 14 dias **não** substitui cópia externa.

---

## 15. Fase 12 — health check, logs e monitoramento

- `GET /health/` faz `SELECT 1` no banco: responde `503` se a conexão falhar. **Limitação**:
  não verifica escrita, migrations pendentes nem serviços externos (MP/WhatsApp/SMTP).
- Logs:
  - aplicação: `/var/www/fran/logs/django.log` (rotação interna 10 MB / 5 arquivos);
  - Gunicorn: `logs/gunicorn_access.log` e `logs/gunicorn_error.log` (config `gunicorn_conf.py`);
  - systemd: `journalctl -u fran -f`.
- Rotação dos logs do Gunicorn (não rotacionados pela aplicação):

```conf
# /etc/logrotate.d/fran
/var/www/fran/logs/gunicorn_*.log {
    daily
    rotate 14
    missingok
    notifempty
    compress
    delaycompress
    copytruncate
    su www-data www-data
}
```

```bash
sudo logrotate -d /etc/logrotate.d/fran
```

- Monitoramento mínimo recomendado: healthcheck via cron (acima) + alerta de disco
  (`df -h /var/backups/fran /var/www/fran/media`) + renovação de certificado
  (`certbot renew --dry-run`) + observação de `systemctl status fran`.
- Sentry/CI/uptime externo permanecem como itens P1 da auditoria original — **não
  implementados nesta etapa**.

---

## 16. Fase 13 — portão de aceite antes de qualquer go-live

- [ ] Fase 1: Python ≥ 3.11, PostgreSQL ≥ 14, Nginx e Certbot instalados.
- [ ] Fase 2: permissões conferidas; `.env`, `media/`, `logs/` fora do Git.
- [ ] Fase 3: `pip check` e `pip-audit` limpos.
- [ ] Fase 4: role da app conecta; `CREATEDB` **removido** após os testes.
- [ ] Fase 5: `.env` `640 root:www-data`, ignorado pelo Git, segredos nunca impressos.
- [ ] Fase 6: `check`, `makemigrations --check`, `migrate` e **286/286 testes no PostgreSQL**.
- [ ] Fase 7: `collectstatic` sem erro de manifesto.
- [ ] Fase 8: `gunicorn --check-config` OK, `systemctl status fran` ativo, `/health/` 200.
- [ ] Fase 9: `nginx -t` OK, HTTPS externo 200, renovação de certificado testada.
- [ ] Fase 10: upload de teste persistido e servido via `/media/`.
- [ ] Fase 11: backup gerado (banco + mídia + manifesto) e **ensaio de restauração em banco
      separado** executado e registrado.
- [ ] Fase 12: logs e alertas verificados.
- [ ] Decisões humanas da Fase 0 registradas e aprovadas (incluindo a conta id=3).
- [ ] Integrações reais (MP/WhatsApp/SMTP) ativadas **somente** com credenciais legítimas e
      testes controlados em sandbox — nenhum valor/dinheiro real nesta etapa.

Se qualquer item falhar, **não publicar**. Registrar o resultado em
`docs/RELATORIO_CORRECOES_P0.md` (ou relatório de implantação específico) antes da virada.

---

## 17. Pontos que permanecem em aberto nesta etapa

1. Nenhuma VPS foi criada ou acessada; nenhum comando deste guia foi executado em Linux.
2. Migração SQLite → PostgreSQL **validada em PostgreSQL 16.16 descartável** (286/286 testes,
   locks reais, concorrência entre processos, backup/restauração) — relatório em
   `docs/RELATORIO_MIGRACAO_POSTGRESQL.md`. Ainda pendente: repetir em Ubuntu/Linux com a
   infraestrutura real (Fases 7–9).
3. Domínio, DNS e certificado reais — decisão humana (Fase 0).
4. Credenciais reais — nenhuma fornecida; placeholders apenas.
5. Conta `aureliosouusaif@gmail.com` (id=3) — confirmação pendente.
6. Dimensionamento definitivo e cópia externa de backup — decisões humanas.
7. **Não houve deploy.** Este documento descreve preparação; não declara o ambiente pronto.
