"""
Unified Media Storage Service supporting Cloudinary CDN (production/cloud)
with automatic fallback to Django local FileSystemStorage (local development).
"""
from __future__ import annotations

import logging
import uuid
from pathlib import Path

import cloudinary.uploader
from django.conf import settings
from django.core.files.storage import default_storage

from .validators import validate_uploaded_image, validate_uploaded_video

logger = logging.getLogger(__name__)


class MediaStorageService:
    """Handles validated uploads and cleanups for images and videos."""

    @classmethod
    def upload_image(cls, file_obj, folder: str = "products") -> dict[str, str]:
        validate_uploaded_image(file_obj)
        return cls._store(file_obj=file_obj, folder=folder, resource_type="image")

    @classmethod
    def upload_video(cls, file_obj, folder: str = "hero") -> dict[str, str]:
        validate_uploaded_video(file_obj)
        return cls._store(file_obj=file_obj, folder=folder, resource_type="video")

    @classmethod
    def _store(cls, file_obj, folder: str, resource_type: str) -> dict[str, str]:
        clean_folder = folder.strip("/")
        if getattr(settings, "CLOUDINARY_ENABLED", False):
            result = cloudinary.uploader.upload(
                file_obj,
                folder=f"solin_cosmetics/{clean_folder}",
                resource_type=resource_type,
                overwrite=True,
                unique_filename=True,
            )
            return {
                "url": result["secure_url"],
                "public_id": result["public_id"],
                "resource_type": resource_type,
                "provider": "cloudinary",
            }

        ext = Path(file_obj.name or "").suffix.lower() or (
            ".mp4" if resource_type == "video" else ".jpg"
        )
        relative_path = f"{clean_folder}/{uuid.uuid4().hex}{ext}"
        saved_path = default_storage.save(relative_path, file_obj)
        media_url = default_storage.url(saved_path)
        return {
            "url": media_url,
            "public_id": f"local:{saved_path}",
            "resource_type": resource_type,
            "provider": "local",
        }

    @classmethod
    def delete_media(cls, public_id: str, resource_type: str = "image") -> bool:
        if not public_id:
            return False

        try:
            if public_id.startswith("local:"):
                rel_path = public_id.removeprefix("local:")
                if default_storage.exists(rel_path):
                    default_storage.delete(rel_path)
                return True

            if getattr(settings, "CLOUDINARY_ENABLED", False):
                cloudinary.uploader.destroy(
                    public_id,
                    resource_type=resource_type,
                    invalidate=True,
                )
                return True
        except Exception as exc:  # pragma: no cover - defensive external cleanup
            logger.warning("Failed to delete media asset %s: %s", public_id, exc)
        return False
