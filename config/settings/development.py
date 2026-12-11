"""Configurações para desenvolvimento local."""

from .base import *  # noqa: F401,F403
from .base import env_bool

DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver", "[::1]"]

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# Desativa exigência de HTTPS para permitir testes locais.
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SECURE_SSL_REDIRECT = False

# Painel de debug do DRF já habilitado em base.py.

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "fran-menezes-dev-cache",
    }
}
