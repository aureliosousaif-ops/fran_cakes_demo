"""Configuração do Gunicorn para produção.

Uso (com o systemd/Nginx documentados em docs/DEPLOY.md)::

    gunicorn --config config/gunicorn_conf.py config.wsgi:application

Nenhuma credencial fica neste arquivo. Todos os valores vêm de variáveis de
ambiente, com padrões seguros para execução local atrás de proxy em 127.0.0.1.
"""

import os

# Escuta somente na interface local; o Nginx faz a terminação TLS.
bind = os.getenv("GUNICORN_BIND", "127.0.0.1:8000")

# 2 threads por worker reduz o número de processos em VPS pequenas.
workers = int(os.getenv("WEB_CONCURRENCY", "3"))
worker_class = "gthread"
threads = int(os.getenv("WEB_THREADS", "2"))
worker_connections = int(os.getenv("WEB_CONNECTIONS", "1000"))

# Requisições de upload/imagem podem demorar mais que o padrão (30s).
timeout = int(os.getenv("GUNICORN_TIMEOUT", "120"))
graceful_timeout = int(os.getenv("GUNICORN_GRACEFUL_TIMEOUT", "60"))
keepalive = int(os.getenv("GUNICORN_KEEPALIVE", "5"))

# Renova workers periodicamente para limitar vazamentos de memória.
max_requests = int(os.getenv("GUNICORN_MAX_REQUESTS", "1000"))
max_requests_jitter = int(os.getenv("GUNICORN_MAX_REQUESTS_JITTER", "100"))
preload_app = False

accesslog = os.getenv("GUNICORN_ACCESS_LOG", "logs/gunicorn_access.log")
errorlog = os.getenv("GUNICORN_ERROR_LOG", "logs/gunicorn_error.log")
loglevel = os.getenv("GUNICORN_LOG_LEVEL", "info")

# Só aceita X-Forwarded-* (incluindo X-Forwarded-Proto, usado pelo Django
# através de SECURE_PROXY_SSL_HEADER) quando o chamador é proxy explícito.
forwarded_allow_ips = os.getenv("TRUSTED_PROXY_IPS", "127.0.0.1")
secure_scheme_headers = {"X-FORWARDED-PROTO": "https"}
