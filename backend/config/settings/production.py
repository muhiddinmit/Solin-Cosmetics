"""Production hardened settings for Solin Cosmetics (Render + Neon PostgreSQL + Cloudinary)."""
import logging
from django.core.exceptions import ImproperlyConfigured
from config.database import build_database_config
from .base import *  # noqa: F401,F403

_logger = logging.getLogger(__name__)

DEBUG = False

if (
    not SECRET_KEY  # noqa: F405
    or SECRET_KEY == "replace-me-with-a-secure-random-secret-key"  # noqa: F405
    or len(SECRET_KEY) < 32  # noqa: F405
):
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY must be set to a strong 32+ character secret in Render Environment Variables."
    )

# Auto-include Render's external hostname when deployed on Render while blocking wildcard '*'
_render_host = normalize_host(env_str("RENDER_EXTERNAL_HOSTNAME", ""))  # noqa: F405
if _render_host:
    if _render_host not in ALLOWED_HOSTS:  # noqa: F405
        ALLOWED_HOSTS.append(_render_host)  # noqa: F405
    _render_origin = f"https://{_render_host}"
    if _render_origin not in CSRF_TRUSTED_ORIGINS:  # noqa: F405
        CSRF_TRUSTED_ORIGINS.append(_render_origin)  # noqa: F405
    if _render_origin not in CORS_ALLOWED_ORIGINS:  # noqa: F405
        CORS_ALLOWED_ORIGINS.append(_render_origin)  # noqa: F405

if "*" in ALLOWED_HOSTS:  # noqa: F405
    _explicit_hosts = [h for h in ALLOWED_HOSTS if h and h != "*"]  # noqa: F405
    if _render_host and _explicit_hosts:
        _logger.warning(
            "Stripped wildcard '*' from DJANGO_ALLOWED_HOSTS on Render; enforcing explicit hosts: %s",
            _explicit_hosts,
        )
        ALLOWED_HOSTS = _explicit_hosts
    else:
        raise ImproperlyConfigured(
            "DJANGO_ALLOWED_HOSTS must explicitly list allowed production domains (wildcard '*' is prohibited)."
        )

if not ALLOWED_HOSTS:  # noqa: F405
    raise ImproperlyConfigured(
        "DJANGO_ALLOWED_HOSTS must explicitly list at least one allowed production domain."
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

# Supports cross-domain Vercel <-> Render deployments via COOKIE_SAMESITE=None when needed
_cookie_samesite = env_str("COOKIE_SAMESITE", "Lax")  # noqa: F405
SESSION_COOKIE_SAMESITE = _cookie_samesite
CSRF_COOKIE_SAMESITE = _cookie_samesite

SECURE_HSTS_SECONDS = env_int("SECURE_HSTS_SECONDS", 31536000)  # noqa: F405
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
