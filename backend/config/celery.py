import os
import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from celery import Celery  # noqa: E402

_default_settings = (
    "config.settings.production"
    if os.getenv("RENDER")
    else "config.settings.development"
)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", _default_settings)

app = Celery("solin_cosmetics")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
