"""
Base Django settings for Solin Cosmetics Marketplace.
Shared across development, testing, and production environments.
"""
from __future__ import annotations

import os
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse

import cloudinary
from dotenv import load_dotenv

from config.database import build_database_config

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"
ADMIN_DASHBOARD_DIR = PROJECT_ROOT / "admin-dashboard"

load_dotenv(PROJECT_ROOT / ".env")


def _strip_quotes(value: str) -> str:
    cleaned = value.strip()
    while len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in {"'", '"'}:
        cleaned = cleaned[1:-1].strip()
    return cleaned


def env_str(name: str, default: str = "") -> str:
    raw = os.getenv(name)
    if raw is None:
        return default
    cleaned = _strip_quotes(raw)
    return cleaned if cleaned != "" else default


def env_bool(name: str, default: bool = False) -> bool:
    cleaned = env_str(name, "")
    if cleaned == "":
        return default
    return cleaned.lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int = 0) -> int:
    cleaned = env_str(name, "")
    if cleaned == "":
        return default
    return int(cleaned)


def env_decimal(name: str, default: str = "0") -> Decimal:
    cleaned = env_str(name, "")
    if cleaned == "":
        return Decimal(default)
    return Decimal(cleaned)


def env_list(name: str, default: list[str] | None = None) -> list[str]:
    cleaned = env_str(name, "")
    if cleaned == "":
        return list(default or [])
    items = [_strip_quotes(part) for part in cleaned.split(",")]
    return [item for item in items if item]


def normalize_host(raw_host: str) -> str:
    cleaned = _strip_quotes(raw_host)
    if not cleaned or cleaned == "*":
        return cleaned
    if "://" in cleaned:
        parsed = urlparse(cleaned)
        return (parsed.hostname or "").strip()
    cleaned = cleaned.split("/")[0].strip()
    if ":" in cleaned and not cleaned.startswith("["):
        cleaned = cleaned.split(":")[0].strip()
    return cleaned


def normalize_origin(raw_origin: str) -> str:
    cleaned = _strip_quotes(raw_origin).rstrip("/")
    if not cleaned or cleaned == "*":
        return ""
    if "://" not in cleaned:
        lowered = cleaned.lower()
        scheme = (
            "http"
            if lowered.startswith(("localhost", "127.0.0.1", "[::1]"))
            else "https"
        )
        cleaned = f"{scheme}://{cleaned}"
    parsed = urlparse(cleaned)
    if not parsed.scheme or not parsed.netloc:
        return ""
    return f"{parsed.scheme.lower()}://{parsed.netloc}"


def env_origin_list(name: str, default: list[str] | None = None) -> list[str]:
    raw_items = env_list(name, default)
    normalized = [normalize_origin(item) for item in raw_items]
    return list(dict.fromkeys([item for item in normalized if item]))


SECRET_KEY = env_str("DJANGO_SECRET_KEY", "")
DEBUG = env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = list(
    dict.fromkeys(
        [
            h
            for h in (
                normalize_host(item)
                for item in env_list("DJANGO_ALLOWED_HOSTS", ["localhost", "127.0.0.1"])
            )
            if h
        ]
    )
)
DJANGO_ADMIN_URL = env_str("DJANGO_ADMIN_URL", "django-admin/").lstrip("/") or "django-admin/"
if not DJANGO_ADMIN_URL.endswith("/"):
    DJANGO_ADMIN_URL += "/"

# ------------------------------------------------------------------------------
# Applications
# ------------------------------------------------------------------------------
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
]

THIRD_PARTY_APPS = [
    "corsheaders",
    "rest_framework",
    "django_filters",
]

LOCAL_APPS = [
    "apps.common",
    "apps.accounts",
    "apps.catalog",
    "apps.cart",
    "apps.orders",
    "apps.payments",
    "apps.reviews",
    "apps.ai_assistant",
    "apps.cms",
    "apps.admin_portal",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

AUTH_USER_MODEL = "accounts.User"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.common.middleware.SecurityHeadersMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [FRONTEND_DIR] if FRONTEND_DIR.exists() else [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# ------------------------------------------------------------------------------
# Database — Neon PostgreSQL Primary Architecture (via DATABASE_URL)
# ------------------------------------------------------------------------------
DATABASE_URL = env_str("DATABASE_URL", "")
DB_ALLOW_LOCAL_SQLITE_FALLBACK = env_bool("DB_ALLOW_LOCAL_SQLITE_FALLBACK", True)
EXPECTED_DB_NAME = env_str("EXPECTED_DB_NAME", "")

DATABASES = {
    "default": build_database_config(
        backend_dir=BACKEND_DIR,
        database_url=DATABASE_URL,
        require_postgres=False,
        allow_dev_sqlite_fallback=DB_ALLOW_LOCAL_SQLITE_FALLBACK,
        expected_db_name=EXPECTED_DB_NAME,
    )
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ------------------------------------------------------------------------------
# Redis Cache & Celery (Automatic in-memory / eager fallback when REDIS_URL unset)
# ------------------------------------------------------------------------------
REDIS_URL = env_str("REDIS_URL", "")

if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
        }
    }
    CELERY_BROKER_URL = env_str("CELERY_BROKER_URL", "") or REDIS_URL
    CELERY_RESULT_BACKEND = env_str("CELERY_RESULT_BACKEND", "") or REDIS_URL
    CELERY_TASK_ALWAYS_EAGER = False
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "solin-local-cache",
        }
    }
    CELERY_BROKER_URL = "memory://"
    CELERY_RESULT_BACKEND = "cache+memory://"
    CELERY_TASK_ALWAYS_EAGER = True
    CELERY_TASK_EAGER_PROPAGATES = True

CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = "Asia/Seoul"

# ------------------------------------------------------------------------------
# Cloudinary & Media Uploads (Automatic local filesystem fallback when unset)
# ------------------------------------------------------------------------------
CLOUDINARY_URL = env_str("CLOUDINARY_URL", "")
CLOUDINARY_CLOUD_NAME = env_str("CLOUDINARY_CLOUD_NAME", "")
CLOUDINARY_API_KEY = env_str("CLOUDINARY_API_KEY", "")
CLOUDINARY_API_SECRET = env_str("CLOUDINARY_API_SECRET", "")

_valid_cloudinary_url = CLOUDINARY_URL.lower().startswith("cloudinary://")
CLOUDINARY_ENABLED = bool(
    _valid_cloudinary_url
    or (CLOUDINARY_CLOUD_NAME and CLOUDINARY_API_KEY and CLOUDINARY_API_SECRET)
)

if CLOUDINARY_ENABLED:
    if _valid_cloudinary_url:
        cloudinary.config(cloudinary_url=CLOUDINARY_URL, secure=True)
    else:
        cloudinary.config(
            cloud_name=CLOUDINARY_CLOUD_NAME,
            api_key=CLOUDINARY_API_KEY,
            api_secret=CLOUDINARY_API_SECRET,
            secure=True,
        )

STATIC_URL = "/static/"
STATIC_ROOT = BACKEND_DIR / "staticfiles"
STATIC_ROOT.mkdir(parents=True, exist_ok=True)
STATICFILES_DIRS = [FRONTEND_DIR] if FRONTEND_DIR.exists() else []
WHITENOISE_USE_FINDERS = DEBUG

MEDIA_URL = "/media/"
MEDIA_ROOT = BACKEND_DIR / "media"

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

MAX_IMAGE_UPLOAD_BYTES = env_int("MAX_IMAGE_UPLOAD_MB", 10) * 1024 * 1024
MAX_VIDEO_UPLOAD_BYTES = env_int("MAX_VIDEO_UPLOAD_MB", 50) * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = MAX_VIDEO_UPLOAD_BYTES + (2 * 1024 * 1024)
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

# ------------------------------------------------------------------------------
# Authentication, Sessions, CSRF & CORS
# ------------------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

SESSION_COOKIE_NAME = "solin_sessionid"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14  # 14 days when "Remember Me" is checked

CSRF_COOKIE_NAME = "solin_csrftoken"
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = "Lax"

FRONTEND_URL = (
    normalize_origin(env_str("FRONTEND_URL", "http://localhost:8000"))
    or "http://localhost:8000"
)
ADMIN_DASHBOARD_URL = (
    normalize_origin(env_str("ADMIN_DASHBOARD_URL", "http://localhost:8080"))
    or "http://localhost:8080"
)
CORS_ALLOW_CREDENTIALS = True
_default_origins = [
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "http://localhost:8080",
    "http://127.0.0.1:8080",
    "http://localhost:3000",
]
CORS_ALLOWED_ORIGINS = list(
    dict.fromkeys(
        [
            o
            for o in [
                *env_origin_list("CORS_ALLOWED_ORIGINS", _default_origins),
                FRONTEND_URL,
                ADMIN_DASHBOARD_URL,
            ]
            if o
        ]
    )
)
CSRF_TRUSTED_ORIGINS = list(
    dict.fromkeys(
        [
            o
            for o in [
                *env_origin_list("CSRF_TRUSTED_ORIGINS", _default_origins),
                FRONTEND_URL,
                ADMIN_DASHBOARD_URL,
            ]
            if o
        ]
    )
)

# ------------------------------------------------------------------------------
# Django REST Framework
# ------------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_PAGINATION_CLASS": "apps.common.pagination.StandardResultsSetPagination",
    "PAGE_SIZE": 12,
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
        "rest_framework.throttling.ScopedRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "180/min",
        "user": "400/min",
        "auth": "12/min",
        "admin_auth": "10/min",
        "password_reset": "6/hour",
        "oauth": "20/min",
        "checkout": "25/min",
        "ai_chat": "30/min",
        "contact": "6/hour",
        "newsletter": "10/hour",
    },
    "EXCEPTION_HANDLER": "apps.common.exceptions.custom_exception_handler",
    "COERCE_DECIMAL_TO_STRING": True,
}

# ------------------------------------------------------------------------------
# Internationalization, Currency & External Integrations
# ------------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Seoul"
USE_I18N = True
USE_TZ = True

DEFAULT_CURRENCY = env_str("DEFAULT_CURRENCY", "KRW").upper()
SECONDARY_DISPLAY_CURRENCY = env_str("SECONDARY_DISPLAY_CURRENCY", "UZS").upper()
DEFAULT_KRW_TO_UZS_RATE = env_decimal("DEFAULT_KRW_TO_UZS_RATE", "9.30")
DEFAULT_KRW_TO_USD_RATE = env_decimal("DEFAULT_KRW_TO_USD_RATE", "0.00072")

# Email
EMAIL_BACKEND = env_str(
    "EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend"
)
EMAIL_HOST = env_str("EMAIL_HOST", "")
EMAIL_PORT = env_int("EMAIL_PORT", 587)
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_HOST_USER = env_str("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env_str("EMAIL_HOST_PASSWORD", "")
DEFAULT_FROM_EMAIL = env_str(
    "DEFAULT_FROM_EMAIL", "Solin Cosmetics <noreply@solincosmetics.com>"
)

# OAuth 2.0
GOOGLE_OAUTH_CLIENT_ID = env_str("GOOGLE_OAUTH_CLIENT_ID", "")
GOOGLE_OAUTH_CLIENT_SECRET = env_str("GOOGLE_OAUTH_CLIENT_SECRET", "")
GOOGLE_OAUTH_REDIRECT_URI = env_str(
    "GOOGLE_OAUTH_REDIRECT_URI", f"{FRONTEND_URL}/auth-callback.html"
)

KAKAO_OAUTH_CLIENT_ID = env_str("KAKAO_OAUTH_CLIENT_ID", "")
KAKAO_OAUTH_CLIENT_SECRET = env_str("KAKAO_OAUTH_CLIENT_SECRET", "")
KAKAO_OAUTH_REDIRECT_URI = env_str(
    "KAKAO_OAUTH_REDIRECT_URI", f"{FRONTEND_URL}/auth-callback.html"
)

# Payments (Sandbox/Live via env)
STRIPE_PUBLIC_KEY = env_str("STRIPE_PUBLIC_KEY", "")
STRIPE_SECRET_KEY = env_str("STRIPE_SECRET_KEY", "")
STRIPE_WEBHOOK_SECRET = env_str("STRIPE_WEBHOOK_SECRET", "")
STRIPE_GOOGLE_PAY_MERCHANT_ID = env_str("STRIPE_GOOGLE_PAY_MERCHANT_ID", "")
STRIPE_SETTLEMENT_CURRENCY = env_str("STRIPE_SETTLEMENT_CURRENCY", "krw").lower()

PAYPAL_MODE = env_str("PAYPAL_MODE", "sandbox").lower()
PAYPAL_CLIENT_ID = env_str("PAYPAL_CLIENT_ID", "")
PAYPAL_CLIENT_SECRET = env_str("PAYPAL_CLIENT_SECRET", "")
PAYPAL_WEBHOOK_ID = env_str("PAYPAL_WEBHOOK_ID", "")
PAYPAL_SETTLEMENT_CURRENCY = env_str("PAYPAL_SETTLEMENT_CURRENCY", "USD").upper()

TOSS_CLIENT_KEY = env_str("TOSS_CLIENT_KEY", "")
TOSS_SECRET_KEY = env_str("TOSS_SECRET_KEY", "")
TOSS_WEBHOOK_SECRET = env_str("TOSS_WEBHOOK_SECRET", "")

# AI Beauty Assistant
AI_ASSISTANT_ENABLED = env_bool("AI_ASSISTANT_ENABLED", True)
AI_DEFAULT_PROVIDER = env_str("AI_DEFAULT_PROVIDER", "gemini").lower()
AI_DEFAULT_MODEL = env_str("AI_DEFAULT_MODEL", "gemini-2.5-flash")
GEMINI_API_KEY = env_str("GEMINI_API_KEY", "")
OPENAI_API_KEY = env_str("OPENAI_API_KEY", "")
ANTHROPIC_API_KEY = env_str("ANTHROPIC_API_KEY", "")

# Security Headers
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
REFERRER_POLICY = "strict-origin-when-cross-origin"

# Logging
_raw_log_level = env_str("DJANGO_LOG_LEVEL", "INFO").upper()
_valid_log_levels = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
DJANGO_LOG_LEVEL = _raw_log_level if _raw_log_level in _valid_log_levels else "INFO"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {
            "format": "[{asctime}] {levelname} {name}: {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "standard",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": DJANGO_LOG_LEVEL,
    },
}
