"""Configurações base, compartilhadas por todos os ambientes."""

import os
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

# BASE_DIR = raiz do repositório ( .../francakes )
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Carrega .env da raiz (se existir). Variáveis já definidas no ambiente
# prevalecem sobre as do arquivo, conforme comportamento padrão do python-dotenv.
load_dotenv(BASE_DIR / ".env")


def env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


SECRET_KEY = os.getenv(
    "SECRET_KEY",
    "django-insecure-dev-only-change-me-before-any-real-deployment",
)
DEBUG = False
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1")

# ---------------------------------------------------------------------------
# Aplicações
# ---------------------------------------------------------------------------
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

THIRD_PARTY_APPS = [
    "rest_framework",
    "rest_framework.authtoken",
    "drf_spectacular",
    "django_filters",
]

# Apps do domínio. Todos registrados desde já para que as fases seguintes
# apenas adicionem modelos/rotas, sem alterar a configuração.
LOCAL_APPS = [
    "apps.core",
    "apps.accounts",
    "apps.website",
    "apps.catalog",
    "apps.inventory",
    "apps.orders",
    "apps.customers",
    "apps.finance",
    "apps.production",
    "apps.payments",
    "apps.whatsapp",
    "apps.marketing",
    "apps.admin_panel",
    "apps.ai_lab",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.SecurityHeadersMiddleware",
    # Deve vir depois da AuthenticationMiddleware para comparar cargo x sessão.
    "apps.core.middleware.RoleSessionMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.brand",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# ---------------------------------------------------------------------------
# Banco de dados
# ---------------------------------------------------------------------------
# Desenvolvimento: SQLite (padrão). Produção: defina DATABASE_URL no .env,
# ex.: postgres://usuario:senha@127.0.0.1:5432/fran_menezes
DATABASES = {
    "default": dj_database_url.config(
        env="DATABASE_URL",
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600 if os.getenv("DATABASE_URL") else 0,
    )
}

AUTH_USER_MODEL = "core.User"
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "accounts:dashboard"
LOGOUT_REDIRECT_URL = "website:home"

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

# ---------------------------------------------------------------------------
# Internacionalização
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Arquivos estáticos e mídia
# ---------------------------------------------------------------------------
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# ---------------------------------------------------------------------------
# E-mail transacional (recuperação de senha, confirmações e LGPD)
# O valor padrão usa o console em desenvolvimento; produção deve configurar SMTP.
# ---------------------------------------------------------------------------
EMAIL_BACKEND = os.getenv("EMAIL_BACKEND") or "django.core.mail.backends.console.EmailBackend"
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL") or "Fran Menezes Doceria <no-reply@localhost>"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Validade do link público de acompanhamento de pedido (dias).
ORDER_TRACKING_TTL_DAYS = int(os.getenv("ORDER_TRACKING_TTL_DAYS", "30"))

# Limite de tentativas de login (por IP + usuário).
LOGIN_MAX_ATTEMPTS = int(os.getenv("LOGIN_MAX_ATTEMPTS", "5"))
LOGIN_LOCKOUT_SECONDS = int(os.getenv("LOGIN_LOCKOUT_SECONDS", "900"))
# Só confiar em X-Forwarded-For quando a requisição vem de proxy explícito e confiável.
TRUST_X_FORWARDED_FOR = env_bool("TRUST_X_FORWARDED_FOR", False)
TRUSTED_PROXY_IPS = env_list("TRUSTED_PROXY_IPS")

# Tamanho máximo de upload (MB) para imagens enviadas ao sistema.
MAX_UPLOAD_MB = float(os.getenv("MAX_UPLOAD_MB", "8"))

# ---------------------------------------------------------------------------
# Cache (local por padrão; Redis em produção via config específica)
# ---------------------------------------------------------------------------
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "fran-menezes-cache",
    }
}

# ---------------------------------------------------------------------------
# DRF
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.TokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 12,
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "60/min",
        "user": "300/min",
    },
    "UNAUTHENTICATED_USER": None,
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Fran Menezes Doceria API",
    "DESCRIPTION": "API pública e administrativa da plataforma da doceria.",
    "VERSION": "1.0.0",
    "LANGUAGE_CODE": "pt-br",
    "SERVE_INCLUDE_SCHEMA": False,
    "ENUM_NAME_OVERRIDES": {
        "DeliveryModeEnum": "apps.orders.models.Order.DELIVERY_CHOICES",
    },
}

# ---------------------------------------------------------------------------
# Identidade da marca (dados reais conhecidos; campos não informados ficam vazios)
# ---------------------------------------------------------------------------
BRAND = {
    "name": "Fran Menezes Doceria",
    "short_name": "Fran Menezes",
    "slogan": "Uma experiência doce começa aqui",
    "instagram_url": "https://www.instagram.com/franmenezesdoceria/",
    # Preenchidos via .env/painel quando o cliente fornecer informações reais.
    "whatsapp_number": os.getenv("BRAND_WHATSAPP_NUMBER", ""),
    "whatsapp_message": os.getenv(
        "BRAND_WHATSAPP_MESSAGE",
        "Olá! Gostaria de fazer uma encomenda.",
    ),
    "address": os.getenv("BRAND_ADDRESS", ""),
    "opening_hours": os.getenv("BRAND_OPENING_HOURS", ""),
    "email": os.getenv("BRAND_EMAIL", ""),
    "google_maps_url": os.getenv("BRAND_GOOGLE_MAPS_URL", ""),
    "site_url": os.getenv("SITE_URL", ""),
}

# ---------------------------------------------------------------------------
# Integrações externas — apenas leitura de configuração nesta fase.
# Nenhuma integração é considerada ativa sem credenciais válidas.
# ---------------------------------------------------------------------------
MERCADOPAGO = {
    "ACCESS_TOKEN": os.getenv("MERCADOPAGO_ACCESS_TOKEN", ""),
    "PUBLIC_KEY": os.getenv("MERCADOPAGO_PUBLIC_KEY", ""),
    "WEBHOOK_SECRET": os.getenv("MERCADOPAGO_WEBHOOK_SECRET", ""),
    "INTEGRATION_ID": os.getenv("MERCADOPAGO_INTEGRATION_ID", ""),
}

WHATSAPP = {
    "ACCESS_TOKEN": os.getenv("WHATSAPP_ACCESS_TOKEN", ""),
    "PHONE_NUMBER_ID": os.getenv("WHATSAPP_PHONE_NUMBER_ID", ""),
    "BUSINESS_ACCOUNT_ID": os.getenv("WHATSAPP_BUSINESS_ACCOUNT_ID", ""),
    "WEBHOOK_VERIFY_TOKEN": os.getenv("WHATSAPP_WEBHOOK_VERIFY_TOKEN", ""),
    "APP_SECRET": os.getenv("WHATSAPP_APP_SECRET", ""),
    "API_VERSION": os.getenv("WHATSAPP_API_VERSION", "v21.0"),
}

AI = {
    "PROVIDER": os.getenv("AI_PROVIDER", "openai"),
    "API_KEY": os.getenv("AI_API_KEY", ""),
    "MODEL": os.getenv("AI_MODEL", "gpt-4o-mini"),
    "BASE_URL": os.getenv("AI_BASE_URL", ""),
}

# Groq — usado pelo Laboratório do Agente IA (SDK oficial `groq`).
# A chave fica exclusivamente no backend e nunca é enviada ao navegador.
GROQ = {
    "API_KEY": os.getenv("GROQ_API_KEY", ""),
    "MODEL": os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
    "TIMEOUT": float(os.getenv("GROQ_TIMEOUT", "30")),
    "MAX_TOKENS": int(os.getenv("GROQ_MAX_TOKENS", "900")),
}

AI_LAB = {
    "MAX_MESSAGES": int(os.getenv("AI_LAB_MAX_MESSAGES", "20")),
    "MAX_INPUT_CHARS": int(os.getenv("AI_LAB_MAX_INPUT_CHARS", "1000")),
    "RATE_PER_MINUTE": int(os.getenv("AI_LAB_RATE_PER_MINUTE", "20")),
    "ALLOWED_USERS": env_list("AI_LAB_ALLOWED_USERS"),
}

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "{levelname} {asctime} {module} {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "INFO",
    },
    "loggers": {
        "django.security": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
    },
}
