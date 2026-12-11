# Relatório de ensaio de infraestrutura Linux (staging) — Fran Menezes Doceria

**Data:** 23/11/2026  
**Objetivo:** validar a infraestrutura real de hospedagem (Ubuntu 24.04 LTS, Python 3.12,
PostgreSQL 16, Gunicorn 23, Nginx, systemd) **sem publicar a loja**.

> **VEREDITO: STAGING NÃO EXECUTADO — NÃO APROVADO.** Não havia ambiente Linux disponível
> neste host. Nenhum serviço systemd, Nginx, HTTPS, Gunicorn ou PostgreSQL em Linux foi
> instalado ou iniciado. Os itens abaixo estão marcados explicitamente como **NÃO EXECUTADO**
> quando não houve execução real. Nada foi simulado.

---

## 1. Ambiente disponível

| Item | Situação constatada |
|---|---|
| Sistema do host | Windows 11 / Python 3.13.17 (`python --version`) |
| Ubuntu 24.04 LTS | **Não disponível** |
| Docker | Instalado, mas o engine Linux não responde: `docker version` → `request returned 500 Internal Server Error for API route and version http://%2F%2F.%2Fpipe%2FdockerDesktopLinuxEngine/v1.56/version` |
| Docker Desktop | Processos iniciados manualmente; após ~65 s o engine continuou com HTTP 500 em `/version` e `/info` |
| Serviço `com.docker.service` | `Stopped`, `StartType=Manual`; `Start-Service` falhou: *“Não é possível abrir o serviço ... no computador '.'”* |
| WSL | `wsl -l -q` não retornou em 30 s (duas tentativas, encerradas por timeout). `Get-WindowsOptionalFeature ... Microsoft-Windows-Subsystem-Linux` não pôde ser consultado |
| VirtualBox / VMware / QEMU | Nenhum executável encontrado (`VBoxManage`, `vmrun`, `qemu-system-x86_64` ausentes) |

**Conclusão:** não existe forma de executar Ubuntu 24.04 neste ambiente. O PostgreSQL 16.16
usado na Etapa 6 era **portátil em Windows** e seu cluster foi encerrado — ele não é um
ambiente Linux e não é reutilizado aqui.

**Sistema operacional e versões (alvo, não instalado):** Ubuntu 24.04 LTS, Python 3.12,
PostgreSQL 16, Django 5.2.19, DRF 3.18.3, Pillow 13.0.0, Gunicorn 23.0.0, psycopg 3.3.9,
WhiteNoise 6.12.0, Nginx (versão a conferir na VPS), systemd (versão a conferir na VPS).

## 2. Serviços instalados e validados

| Serviço | Status nesta etapa |
|---|---|
| Django | **NÃO EXECUTADO EM LINUX**. `check --settings=config.settings.production` executado no host Windows: 0 issues |
| Gunicorn 23 | **NÃO EXECUTADO**. O binário depende de `fcntl`; `--check-config` falha no Windows. Config validada por importação na Etapa 4 |
| PostgreSQL 16 | **NÃO INSTALADO EM LINUX**. Validado em Windows na Etapa 6 (cluster portátil encerrado) |
| Nginx | **NÃO INSTALADO / NÃO TESTADO** (`nginx -t` não executado) |
| WhiteNoise | **Executado localmente**: `collectstatic` com `config.settings.production` concluiu (178 arquivos, 510 processados, `staticfiles/staticfiles.json` com 178 entradas). Isso **não** valida o serving via Nginx |
| systemd | **NÃO EXECUTADO** (unidades preparadas, nunca carregadas por `systemctl`) |
| HTTPS / Certbot | **NÃO EXECUTADO**. Nenhum domínio real foi informado; nenhum certificado emitido |

## 3. Configurações preparadas (artefatos versionados)

| Arquivo | Conteúdo | Aplicado? |
|---|---|---|
| `deploy/provision_ubuntu_24_04.sh` | apt, usuário `www-data`, diretórios, venv, `pip install -r requirements.txt`, criação interativa de role/banco PostgreSQL, `.env` 640 `root:www-data`, instalação das unidades | **Não** |
| `deploy/fran.service` | systemd: `User=www-data`, `WorkingDirectory=/var/www/fran`, `EnvironmentFile`, `Environment=DJANGO_SETTINGS_MODULE=config.settings.production`, `ExecStartPre=--check-config`, `ExecStart`, `ExecReload`, `Restart=always`, journal | **Não** |
| `deploy/fran-backup.service` + `deploy/fran-backup.timer` | backup diário 03:00 com `backup_db --keep 14`, `Persistent=true` | **Não** |
| `deploy/nginx-fran.conf` | proxy reverso para `127.0.0.1:8000`, `client_max_body_size 12M`, `/static/` e `/media/`, cabeçalhos `X-Forwarded-*`, `proxy_read_timeout 130s`, blocos HTTP→HTTPS. `<DOMINIO_REAL>` é placeholder | **Não** |
| `deploy/logrotate-fran.conf` | rotação dos logs do Gunicorn (14 dias, `copytruncate`) | **Não** |
| `deploy/verify_staging.sh` | checklist executável de verificação (pode ser rodado na VPS) | **Não** |

**Decisão de cabeçalhos:** Django já envia `X-Content-Type-Options`, `X-Frame-Options`,
`Referrer-Policy` e HSTS via `SecurityMiddleware` + `apps.core.middleware.SecurityHeadersMiddleware`.
O template Nginx **não duplica** esses cabeçalhos, para evitar valores conflitantes.

**Validação sintática disponível:** `bash -n deploy/provision_ubuntu_24_04.sh` e
`bash -n deploy/verify_staging.sh` → sem erros de sintaxe. Isso **não** substitui execução.

## 4. Testes executados neste host (todos fora do Linux)

| Verificação | Comando | Resultado |
|---|---|---|
| Check de produção | `python manage.py check --settings=config.settings.production` | 0 issues |
| Drift de migrations | `python manage.py makemigrations --check --dry-run` | *No changes detected* |
| Collectstatic com WhiteNoise | `python manage.py collectstatic --noinput --clear --settings=config.settings.production` | 178 arquivos copiados, 510 pós-processados, manifesto com 178 entradas; `app.css` e `chart.umd.js` presentes |
| Suíte completa (SQLite local) | `python manage.py test --settings=config.settings.testing` | **286/286 OK** |
| Lint dos scripts | `bash -n deploy/*.sh` | sem erros |

**Não foi possível executar no Linux:** inicialização/reinício/recuperação do systemd, logs
`journalctl -u fran`, `systemctl enable` e reboot, `nginx -t`, Certbot, `ss -ltnp`,
`/health/` via Nginx/HTTPS, integração real de upload/mídia via Nginx, backup em cron/timer,
testes de integração no ambiente Linux (login, catálogo, checkout, pedidos, estoque,
financeiro, laboratório IA com mocks — estes passaram em SQLite/PostgreSQL no Windows,
não em Linux).

## 5. Falhas encontradas e correções

| # | Falha | Correção |
|---|---|---|
| 1 | `collectstatic --settings=config.settings.production` abortava com `whitenoise.storage.MissingFileError`: `static/vendor/chart.umd.js` referenciava `chart.umd.js.map`, ausente no repositório | Removido apenas o comentário `//# sourceMappingURL=chart.umd.js.map` de `static/vendor/chart.umd.js`. `collectstatic` passou e o manifesto foi gerado |
| 2 | `docker version` retorna HTTP 500; Docker Desktop não sobe o engine Linux | **Não corrigível neste host** — registrar como pendência de infraestrutura |
| 3 | WSL não responde | **Não corrigível neste host** — registrar como pendência de infraestrutura |

Após a correção 1, a suíte SQLite foi repetida: 286/286 OK (sem regressão).
`db.sqlite3` continua com o mesmo SHA-256 da Etapa 6
(`031de515fbcb1a8a968106c2939134f35e1fb9b925bc8dc58bb5059545c97a94`).

## 6. Procedimento reproduzível para o staging real

```bash
# 1) VPS Ubuntu 24.04 LTS — código em /var/www/fran, sem domínio ainda
sudo bash deploy/provision_ubuntu_24_04.sh /var/www/fran

# 2) preencher .env com valores reais (decisão humana) e validar
cd /var/www/fran
sudo -u www-data .venv/bin/python manage.py check --settings=config.settings.production

# 3) banco de staging descartável, migrations e testes
export DATABASE_URL='postgres://<USUARIO>:<SENHA>@127.0.0.1:5432/<BANCO_STAGING>'
sudo -u www-data env DATABASE_URL="$DATABASE_URL" .venv/bin/python manage.py migrate --settings=config.settings.development
sudo -u www-data env DATABASE_URL="$DATABASE_URL" .venv/bin/python manage.py test --settings=config.settings.development   # esperado 286/286

# 4) estáticos, serviços e proxy
sudo -u www-data env DATABASE_URL="$DATABASE_URL" .venv/bin/python manage.py collectstatic --noinput --settings=config.settings.production
sudo systemctl enable --now fran fran-backup.timer
curl -i http://127.0.0.1:8000/health/          # Gunicorn direto — deve ser 200

# 5) somente após domínio/DNS reais
sed -i 's/<DOMINIO_REAL>/dominio-real/g' deploy/nginx-fran.conf
sudo install -m 644 deploy/nginx-fran.conf /etc/nginx/sites-available/fran
sudo ln -sf /etc/nginx/sites-available/fran /etc/nginx/sites-enabled/fran
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d dominio-real -d www.dominio-real

# 6) checklist completo
DOMINIO_REAL=dominio-real RUN_TESTS=1 sudo -u www-data bash deploy/verify_staging.sh
```

**Pontos que dependem de decisão humana:** domínio e DNS, certificado, SECRET_KEY,
ALLOWED_HOSTS, SITE_URL, credenciais do banco, credenciais de pagamento/WhatsApp/SMTP,
política de backup externo e a conta `aureliosouusaif@gmail.com` (id=3, ainda em observação).

## 7. Pendências por item solicitado

| Solicitação | Status |
|---|---|
| Ubuntu 24.04 + Python 3.12 + PostgreSQL 16 | **NÃO EXECUTADO** (host é Windows) |
| Instalar/validar Django, Gunicorn, PostgreSQL, Nginx, WhiteNoise, systemd | **NÃO EXECUTADO EM LINUX** (WhiteNoise validado localmente) |
| Serviço systemd dedicado, usuário sem privilégios, restart/recovery, logs | **NÃO EXECUTADO** (unidades preparadas) |
| Confirmar Django não exposto à internet | **NÃO EXECUTADO** (`bind=127.0.0.1:8000` declarado; `ss`/UFW não rodados) |
| Proxy reverso, cabeçalhos, limite de upload, HTTPS | **NÃO EXECUTADO** (template preparado; domínio não informado) |
| Collectstatic, CSS/JS/imagens via Nginx, mídia persistente, permissões, reboot | **PARCIAL**: collectstatic e manifesto OK no Windows; resto **NÃO EXECUTADO** |
| Backup PG + mídia, manifesto/SHA-256, retenção, cron/timer, restore em banco separado | **Validado em Windows (Etapa 6)**; timer preparado, **NÃO EXECUTADO EM LINUX** |
| `/health/`, logs Django/Gunicorn/Nginx, alertas, disco, reboot | **NÃO EXECUTADO EM LINUX** |
| Não rodar como root, não versionar `.env`, não expor PG, restringir portas | Configurações preparadas; **verificação em Linux NÃO EXECUTADA** |
| Testes de integração em Linux | **NÃO EXECUTADOS EM LINUX** (286/286 em SQLite e PostgreSQL no Windows) |

## 8. Veredito

**STAGING LINUX: NÃO EXECUTADO → NÃO APROVADO.** O que foi preparado são artefatos
reproduzíveis e verificações independentes de sistema operacional; nenhum resultado de
infraestrutura Linux foi inventado. A aprovação do staging depende de executar o procedimento
da seção 6 em uma VPS Ubuntu 24.04 real e anexar as evidências (`systemctl status`,
`journalctl`, `nginx -t`, `curl /health/`, `ss`, `df`, manifesto de backup e suíte 286/286).

**Nenhum deploy público, pagamento, estorno ou mensagem real foi realizado.**
