#!/usr/bin/env bash
# Provisionamento REPRODUZÍVEL de staging — Ubuntu 24.04 LTS / Python 3.12 / PostgreSQL 16.
# NÃO executa deploy público. NÃO contém credenciais. NÃO configura domínio.
# Uso: sudo bash deploy/provision_ubuntu_24_04.sh /var/www/fran
set -euo pipefail

APP_DIR="${1:-/var/www/fran}"
BACKUP_DIR="/var/backups/fran"
DB_ROLE="fran_app"
DB_NAME="fran_menezes_staging"

echo "== 1/8 Sistema e pacotes =="
. /etc/os-release
echo "OS: $PRETTY_NAME"
python3 --version     # conferir >= 3.11; Ubuntu 24.04 traz 3.12
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y \
  python3 python3-venv python3-dev build-essential \
  git curl unzip rsync logrotate ca-certificates \
  postgresql postgresql-client nginx certbot python3-certbot-nginx

echo "== 2/8 Serviços =="
systemctl enable --now postgresql
pg_isready

echo "== 3/8 Usuário sem privilégios e diretórios =="
id www-data >/dev/null 2>&1 || useradd -r -s /usr/sbin/nologin -d "$APP_DIR" -m www-data
mkdir -p "$APP_DIR"/{logs,media,staticfiles,backups} "$BACKUP_DIR"
# O código já deve estar em $APP_DIR (git clone feito fora deste script).

echo "== 4/8 PostgreSQL (senha digitada interativamente, sem segredo no script) =="
sudo -u postgres psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='$DB_ROLE'" | grep -q 1 || \
  sudo -u postgres createuser --pwprompt "$DB_ROLE"
sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='$DB_NAME'" | grep -q 1 || \
  sudo -u postgres createdb -O "$DB_ROLE" -E UTF8 "$DB_NAME"
sudo -u postgres psql -c "ALTER ROLE $DB_ROLE SET client_encoding = 'UTF8';"
sudo -u postgres psql -c "ALTER ROLE $DB_ROLE SET timezone = 'UTC';"
echo "CREATEDB somente até os testes terminarem:"
sudo -u postgres psql -c "ALTER ROLE $DB_ROLE CREATEDB;"

echo "== 5/8 venv e dependências =="
sudo -u www-data python3 -m venv "$APP_DIR/.venv"
sudo -u www-data "$APP_DIR/.venv/bin/pip" install --upgrade pip setuptools wheel
sudo -u www-data "$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/requirements.txt"
sudo -u www-data "$APP_DIR/.venv/bin/pip" check
"$APP_DIR/.venv/bin/python" -c "import django, rest_framework, PIL, gunicorn, psycopg; print(django.get_version(), rest_framework.VERSION, PIL.__version__, gunicorn.__version__, psycopg.__version__)"

echo "== 6/8 .env (preenchimento humano obrigatório) =="
sudo -u www-data cp "$APP_DIR/.env.example" "$APP_DIR/.env"
chown root:www-data "$APP_DIR/.env"
chmod 640 "$APP_DIR/.env"
echo "EDITAR $APP_DIR/.env AGORA: SECRET_KEY, ALLOWED_HOSTS, SITE_URL, DATABASE_URL."
echo "GERAR SECRET_KEY: sudo -u www-data $APP_DIR/.venv/bin/python -c \"from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())\""
read -r -p "Pressione Enter após preencher o .env... "

echo "== 7/8 Permissões =="
chown -R www-data:www-data "$APP_DIR"
chmod 750 "$APP_DIR/logs" "$APP_DIR/media" "$APP_DIR/backups" "$BACKUP_DIR"
chmod 755 "$APP_DIR/staticfiles"

echo "== 8/8 Instalar unidades (ainda sem iniciar) =="
install -m 644 "$APP_DIR/deploy/fran.service" /etc/systemd/system/fran.service
install -m 644 "$APP_DIR/deploy/fran-backup.service" /etc/systemd/system/fran-backup.service
install -m 644 "$APP_DIR/deploy/fran-backup.timer" /etc/systemd/system/fran-backup.timer
install -m 644 "$APP_DIR/deploy/logrotate-fran.conf" /etc/logrotate.d/fran
systemctl daemon-reload

echo "PROVISIONAMENTO CONCLUÍDO. Não iniciar serviços nem publicar antes do checklist."
