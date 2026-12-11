# Deploy em VPS (produção)

> **Procedimento completo, requisitos e portões de verificação:**
> `docs/GUIA_IMPLANTACAO_VPS.md` e `docs/REQUISITOS_VPS.md`.
> Todo valor entre `<...>` abaixo é **placeholder** — substituir por decisão humana.

## 1. Pré-requisitos

Ubuntu 24.04 LTS (ou 26.04 LTS), **Python ≥ 3.11** (recomendado 3.12), PostgreSQL ≥ 14
(recomendado 16), Nginx, Certbot e domínio real apontando para a VPS.
O SQLite local **não** deve ser usado em produção; a migração para PostgreSQL ainda
precisa ser validada em staging (ver guia, Fase 6).

## 2. Ambiente

```bash
python -m venv /var/www/fran/.venv
source /var/www/fran/.venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Preencha no `.env` (veja `.env.example`):

- `SECRET_KEY` ( gere com `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"` )
- `DJANGO_DEBUG=False`
- `ALLOWED_HOSTS=www.<DOMINIO_REAL>,<DOMINIO_REAL>`
- `DATABASE_URL=postgres://<USUARIO_BD>:<SENHA_BD>@127.0.0.1:5432/<BANCO>`
- `SITE_URL=https://www.<DOMINIO_REAL>`
- Credenciais de pagamento/WhatsApp/IA **somente quando forem ativadas**

## 3. Banco e estáticos

```bash
python manage.py migrate
python manage.py createsuperuser
npm install && npm run build:css   # se alterou tokens/componentes
python manage.py collectstatic --noinput
python manage.py check --settings=config.settings.production
```

O CSS compilado já está versionado, então o build Node não é obrigatório em produção.

## 4. Serviço (systemd)

`gunicorn` está no `requirements.txt`. A configuração de produção é
`config/gunicorn_conf.py`; parâmetros como `WEB_CONCURRENCY`, `WEB_THREADS`,
`GUNICORN_TIMEOUT` e `GUNICORN_BIND` podem ser sobrescritos no `.env`.
O modo de desenvolvimento local (`manage.py runserver`) não é alterado.

```bash
mkdir -p /var/www/fran/logs /var/www/fran/media
```

```ini
[Unit]
Description=Fran Menezes Doceria (Gunicorn)
After=network.target

[Service]
User=www-data
Group=www-data
WorkingDirectory=/var/www/fran
EnvironmentFile=/var/www/fran/.env
Environment="DJANGO_SETTINGS_MODULE=config.settings.production"
ExecStart=/var/www/fran/.venv/bin/gunicorn \
  --config config/gunicorn_conf.py config.wsgi:application
ExecReload=/bin/kill -s HUP $MAINPID
KillMode=mixed
TimeoutStopSec=90
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

```bash
# validação da configuração antes de subir o serviço
.venv/bin/gunicorn --config config/gunicorn_conf.py --check-config
sudo systemctl daemon-reload
sudo systemctl enable --now fran
sudo systemctl status fran --no-pager
curl -i http://127.0.0.1:8000/health/   # deve responder 200 {"status":"ok",...}
```

> **Validação nesta etapa (sem deploy):** o binário do Gunicorn depende de `fcntl` e
> não executa no Windows. Foram validados neste ambiente a importação de
> `config/gunicorn_conf.py`, o carregamento de `config.wsgi:application` com
> `config.settings.production` e `manage.py check --production` (todos OK). A
> inicialização real do processo e o `curl /health/` devem ser executados na VPS
> Linux no momento do deploy — permanece como pendência de deploy, não como
> bloqueante de código.

> `TRUSTED_PROXY_IPS` deve conter apenas o IP do Nginx (por padrão `127.0.0.1`).
> `TRUST_X_FORWARDED_FOR=True` só é necessário se o Nginx estiver em outra máquina.
> Nunca confie em `X-Forwarded-For` enviado diretamente pelo cliente (o rate limit
> de login e o `AuditLog` usam a mesma regra).

## 5. Nginx (HTTPS)

```nginx
server {
    listen 80;
    server_name <DOMINIO_REAL> www.<DOMINIO_REAL>;
    return 301 https://$host$request_uri;
}
server {
    listen 443 ssl http2;
    server_name <DOMINIO_REAL> www.<DOMINIO_REAL>;
    ssl_certificate /etc/letsencrypt/live/<DOMINIO_REAL>/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/<DOMINIO_REAL>/privkey.pem;

    client_max_body_size 10M;
    location /static/ { alias /var/www/fran/staticfiles/; }
    location /media/  { alias /var/www/fran/media/; }
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Certificado: `certbot --nginx -d <DOMINIO_REAL> -d www.<DOMINIO_REAL>` (somente após o DNS
real apontar para a VPS). Verificação: `certbot renew --dry-run`.

## 6. Webhooks

- Mercado Pago: `https://<DOMINIO_REAL>/webhooks/mercadopago/` (eventos `payment`).
- WhatsApp: `https://<DOMINIO_REAL>/webhooks/whatsapp/` (ver token e segredo no `.env`).

Variáveis de IA e laboratório (somente backend): `AI_PROVIDER`, `AI_API_KEY`, `AI_MODEL`,
`AI_BASE_URL`, `GROQ_API_KEY`, `GROQ_MODEL`, `GROQ_TIMEOUT`, `GROQ_MAX_TOKENS`,
`AI_LAB_MAX_MESSAGES`, `AI_LAB_MAX_INPUT_CHARS`, `AI_LAB_RATE_PER_MINUTE`,
`AI_LAB_ALLOWED_USERS`. A chave Groq nunca chega ao navegador; o laboratório fica em
`/painel/laboratorio-ia/`.

Segurança adicional: `LOGIN_MAX_ATTEMPTS`, `LOGIN_LOCKOUT_SECONDS`, `MAX_UPLOAD_MB`,
`ORDER_TRACKING_TTL_DAYS`, `SECURE_HSTS_SECONDS`.

## 7. Backups

```bash
python manage.py backup_db --output-dir /var/backups/fran --keep 14
```

Agende no crontab (diário às 3h):

```
0 3 * * * cd /var/www/fran && .venv/bin/python manage.py backup_db --output-dir /var/backups/fran --keep 14
```

O comando usa `pg_dump --no-owner --no-privileges` em PostgreSQL e `sqlite3.Connection.backup()`
em SQLite (ou `dumpdata` em memória). Também empacota `media/` em `media-<stamp>.tar.gz` e
grava `manifest-<stamp>.json` com SHA-256 do banco e da mídia. Resultados são registrados
em `backups/backup.log`. A retenção `--keep` remove conjuntos antigos (banco, mídia e manifesto).
Use `--skip-media` apenas se a mídia estiver em storage externo com backup próprio.

### Restauração (ensaio obrigatório antes do go-live)

```bash
# 1) restaurar em AMBIENTE ISOLADO — nunca sobre o banco atual
python manage.py restore_db \
  --file /var/backups/fran/fran-20261123-005807.sqlite3.gz \
  --manifest /var/backups/fran/manifest-20261123-005807.json \
  --target /tmp/ensaio/restaurado.sqlite3 \
  --media-file /var/backups/fran/media-20261123-005807.tar.gz \
  --media-target /tmp/ensaio/media

# 2) validar
python -c "import sqlite3; c=sqlite3.connect('file:/tmp/ensaio/restaurado.sqlite3?mode=ro',uri=True); print(c.execute('PRAGMA integrity_check').fetchone()[0])"
python manage.py check
```

O comando valida o SHA-256 do manifesto, exige `--confirm-replace` para sobrescrever o banco
ou a mídia atuais e imprime o resultado do `PRAGMA integrity_check`. **Ele não restaura
`.sql.gz` do PostgreSQL**: nesse caso use `psql` em um **banco separado**, sem `--clean`
direto em produção — procedimento completo no `docs/GUIA_IMPLANTACAO_VPS.md`, Fase 11.
Repita o ensaio mensalmente e registre o resultado em `backups/backup.log`.

## 8. Monitoramento e checks

- `GET /health/` responde 503 se o banco estiver indisponível.
- `python manage.py check --settings=config.settings.production`
- Logs em `logs/django.log` (rotação 10 MB / 5 arquivos).

## 9. Pós-deploy

1. Cadastrar produtos, categorias, grupos de opções e receitas no painel.
2. Preencher contatos reais da marca em `.env` (telefone, endereço, horários).
3. Substituir os placeholders pelos assets originais (ver `docs/ASSETS.md`).
4. Ativar integrações externas **somente** com credenciais reais e testar webhooks.
