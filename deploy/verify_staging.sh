#!/usr/bin/env bash
# Checklist EXECUTÁVEL de staging Linux. Não inicia serviços, não publica, não envia dados reais.
# Uso: cd /var/www/fran && sudo -u www-data bash deploy/verify_staging.sh
#      DOMINIO_REAL=exemplo.com.br ...   # somente se o domínio real existir
set -uo pipefail

APP_DIR="${APP_DIR:-/var/www/fran}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/fran}"
VENV="$APP_DIR/.venv/bin"
FALHAS=0

check() {
  local nome="$1"; shift
  if "$@" >/dev/null 2>&1; then
    echo "OK    $nome"
  else
    echo "FALHA $nome"
    FALHAS=$((FALHAS + 1))
  fi
}

echo "=== Sistema ==="
. /etc/os-release
echo "OS: $PRETTY_NAME"
python3 --version
psql --version
nginx -v 2>&1
"$VENV/gunicorn" --version

echo "=== Código e ambiente ==="
cd "$APP_DIR"
check ".env ignorado pelo Git" git check-ignore -q .env
check ".env modo 640" test "$(stat -c %a .env)" = 640
check "pip check" "$VENV/pip" check
check "Django check (produção)" "$VENV/python" manage.py check --settings=config.settings.production
check "sem migrations pendentes" "$VENV/python" manage.py makemigrations --check --dry-run
check "config Gunicorn" "$VENV/gunicorn" --config config/gunicorn_conf.py --check-config

echo "=== Serviços ==="
check "PostgreSQL ativo" systemctl is-active --quiet postgresql
check "Gunicorn ativo" systemctl is-active --quiet fran
check "Nginx ativo" systemctl is-active --quiet nginx
check "timer de backup ativo" systemctl is-active --quiet fran-backup.timer

echo "=== Rede (Django NÃO pode estar exposto) ==="
echo "Porta 8000 deve escutar somente em 127.0.0.1:"
ss -ltnp | grep ':8000' || echo "FALHA: nada escutando em 8000"
check "healthcheck local" curl -fsS http://127.0.0.1:8000/health/
if [ -n "${DOMINIO_REAL:-}" ]; then
  check "HTTPS externo" curl -fsS "https://$DOMINIO_REAL/health/"
else
  echo "PENDENTE: HTTPS externo (DOMINIO_REAL não informado — domínio é decisão humana)"
fi
echo "UFW:"
sudo ufw status 2>/dev/null | head -12 || true

echo "=== Estáticos e mídia ==="
check "manifesto WhiteNoise" test -f staticfiles/staticfiles.json
check "CSS compilado" test -f staticfiles/dist/app.css
check "diretório media gravável" test -w media
if [ -n "${DOMINIO_REAL:-}" ]; then
  check "CSS via Nginx" curl -fsSI "https://$DOMINIO_REAL/static/dist/app.css"
  check "health via Nginx" curl -fsSI "https://$DOMINIO_REAL/health/"
fi

echo "=== Backup ==="
ls -lh "$BACKUP_DIR" | tail -8
check "existe backup de banco" bash -c "ls $BACKUP_DIR/fran-*.sql.gz >/dev/null 2>&1"
check "existe manifesto" bash -c "ls $BACKUP_DIR/manifest-*.json >/dev/null 2>&1"
check "existe mídia" bash -c "ls $BACKUP_DIR/media-*.tar.gz >/dev/null 2>&1"
"$VENV/python" - <<'PY'
import glob, hashlib, json, os, sys
manifests = sorted(glob.glob(os.environ.get("BACKUP_DIR", "/var/backups/fran") + "/manifest-*.json"))
if not manifests:
    print("FALHA: nenhum manifesto"); sys.exit(1)
m = json.load(open(manifests[-1], encoding="utf-8"))
p = os.path.join(os.path.dirname(manifests[-1]), m["database_file"])
actual = hashlib.sha256(open(p, "rb").read()).hexdigest()
print("OK    SHA-256 do backup:", "confere" if actual == m["database_sha256"] else "DIVERGENTE")
sys.exit(0 if actual == m["database_sha256"] else 1)
PY

echo "=== Disco e logs ==="
df -h "$APP_DIR" "$BACKUP_DIR"
journalctl -u fran -n 20 --no-pager 2>/dev/null | tail -20 || true
tail -20 "$APP_DIR/logs/gunicorn_error.log" 2>/dev/null || true
tail -20 /var/log/nginx/error.log 2>/dev/null || true

echo "=== Testes (opcional: RUN_TESTS=1) ==="
if [ "${RUN_TESTS:-0}" = "1" ]; then
  check "suíte completa" "$VENV/python" manage.py test --settings=config.settings.development
else
  echo "PENDENTE: suíte completa (defina RUN_TESTS=1 com DATABASE_URL de staging)"
fi

echo "=== Resultado ==="
if [ "$FALHAS" -eq 0 ]; then echo "CHECKLIST SEM FALHAS (itens PENDENTES acima continuam em aberto)"; else echo "FALHAS: $FALHAS"; fi
exit "$FALHAS"
