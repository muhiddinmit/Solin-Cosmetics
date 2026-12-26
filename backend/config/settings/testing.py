"""Automated test suite settings for Solin Cosmetics."""
from .base import *  # noqa: F401,F403

DEBUG = False
SECRET_KEY = "django-insecure-test-only-key-not-used-in-production-0123456789"

# Use isolated test DB (uses DATABASE_URL test DB if RUN_TESTS_ON_POSTGRES=True, else fast isolated SQLite)
if not env_bool("RUN_TESTS_ON_POSTGRES", False):  # noqa: F405
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": ":memory:",
        }
    }

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "solin-test-cache",
    }
}

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
CLOUDINARY_ENABLED = False
