# Instalação e configuração

## 1. Requisitos

- Python 3.10+ (ambiente validado com Python 3.13)
- Node.js 18+ (apenas para recompilar o CSS)
- PostgreSQL 14+ **somente em produção** (desenvolvimento usa SQLite)

## 2. Ambiente local

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Gere uma `SECRET_KEY` forte:

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

## 3. Banco de dados

### Desenvolvimento

Padrão: SQLite em `db.sqlite3`. Não é necessária nenhuma variável.

### Produção (VPS)

1. Crie o banco no PostgreSQL:

```sql
CREATE USER fran_user WITH PASSWORD 'senha-forte-aqui';
CREATE DATABASE fran_menezes OWNER fran_user;
```

2. No `.env` da VPS:

```env
DJANGO_DEBUG=False
SECRET_KEY=<chave-gerada>
ALLOWED_HOSTS=www.franmenezesdoceria.com.br,franmenezesdoceria.com.br
DATABASE_URL=postgres://fran_user:senha-forte-aqui@127.0.0.1:5432/fran_menezes
SECURE_SSL_REDIRECT=True
```

3. Aplique migrações e colete estáticos:

```bash
python manage.py migrate
python manage.py collectstatic --noinput
```

4. Sirva via gunicorn + nginx (o WhiteNoise já cuida dos arquivos estáticos):

```bash
gunicorn config.wsgi:application --bind 127.0.0.1:8000 --workers 3
```

## 4. Variáveis de integrações

Todas estão documentadas em `.env.example`. Regras importantes:

- **Mercado Pago**: deixar em branco mantém o checkout indisponível com mensagem clara.
  Nunca marcar pedido como pago pelo retorno do navegador; apenas por webhook validado.
- **WhatsApp**: o webhook de verificação usa `WHATSAPP_WEBHOOK_VERIFY_TOKEN` e as
  assinaturas são validadas com `WHATSAPP_APP_SECRET`.
- **IA**: `AI_API_KEY` habilita o modelo. O agente só poderá consultar dados do sistema
  por meio de ferramentas controladas pelo backend.

## 5. Testes

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

## 6. Backups (preparação)

Em produção, configurar rotina diária:

```bash
pg_dump -U fran_user fran_menezes | gzip > /var/backups/fran/$(date +%F).sql.gz
```

Automação disponível: `python manage.py backup_db --output-dir /var/backups/fran --keep 14`
(funciona com SQLite e PostgreSQL). Veja `docs/DEPLOY.md`.
