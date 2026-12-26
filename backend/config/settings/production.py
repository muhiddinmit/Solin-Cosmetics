"""Production hardened settings for Solin Cosmetics (Render + Neon PostgreSQL + Cloudinary)."""
from django.core.exceptions import ImproperlyConfigured
from config.database import build_database_config
from .base import *  # noqa: F401,F403

DEBUG = False

if not SECRET_KEY or SECRET_KEY == "replace-me-with-a-secure-random-secret-key" or len(SECRET_KEY) < 32:  # noqa: F405
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY must be set to a strong 32+ character secret in production."
    )

# Strictly enforce PostgreSQL in production — SQLite and missing DATABASE_URL are prohibited
DATABASES = {
    "default": build_database_config(
        backend_dir=BACKEND_DIR,  # noqa: F405
        database_url=DATABASE_URL,  # noqa: F405
        require_postgres=True,
        allow_dev_sqlite_fallback=False,
        expected_db_name=EXPECTED_DB_NAME,  # noqa: F405
    )
}

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", True)  # noqa: F405
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

SECURE_HSTS_SECONDS = env_int("SECURE_HSTS_SECONDS", 31536000)  # noqa: F405
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
