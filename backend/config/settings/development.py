"""Local development settings for Solin Cosmetics."""
from django.core.management.utils import get_random_secret_key
from .base import *  # noqa: F401,F403

DEBUG = env_bool("DJANGO_DEBUG", True)  # noqa: F405

if not SECRET_KEY or SECRET_KEY == "replace-me-with-a-secure-random-secret-key":  # noqa: F405
    SECRET_KEY = get_random_secret_key()

SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
