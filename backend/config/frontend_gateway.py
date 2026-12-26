"""
Path-traversal-safe static frontend gateway allowing Django to serve the pure
HTML5 / CSS3 / Vanilla ES6+ `frontend/` bundle seamlessly in local development
and unified deployments while keeping `frontend/` 100% framework-free and
independently deployable to Vercel.
"""
from __future__ import annotations

import mimetypes
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("image/avif", ".avif")


def serve_frontend(request, resource_path: str = ""):
    frontend_root: Path = Path(settings.FRONTEND_DIR).resolve()
    if not frontend_root.exists():
        raise Http404("Frontend directory has not been initialized.")

    cleaned = resource_path.strip("/")
    if not cleaned:
        target = frontend_root / "index.html"
    elif cleaned.startswith("products/") and "/" not in cleaned.removeprefix("products/"):
        target = frontend_root / "product.html"
    else:
        candidate = (frontend_root / cleaned).resolve()
        # Enforce strict directory confinement (blocks .. traversal)
        if frontend_root not in candidate.parents and candidate != frontend_root:
            raise Http404("Invalid path.")

        if candidate.is_dir():
            target = candidate / "index.html"
        elif candidate.is_file():
            target = candidate
        elif candidate.with_suffix(".html").is_file():
            target = candidate.with_suffix(".html")
        else:
            raise Http404("Page not found.")

    if not target.is_file():
        raise Http404("Resource not found.")

    content_type, _ = mimetypes.guess_type(str(target))
    return FileResponse(
        target.open("rb"),
        content_type=content_type or "application/octet-stream",
    )
