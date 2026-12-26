"""Strict file-upload security validators (size, extension, MIME, and magic bytes)."""
from pathlib import Path
from PIL import Image, UnidentifiedImageError
from django.conf import settings
from rest_framework.exceptions import ValidationError

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"}
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP", "GIF", "AVIF"}

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".webm"}
ALLOWED_VIDEO_CONTENT_TYPES = {"video/mp4", "video/webm"}


def validate_uploaded_image(uploaded_file) -> None:
    if uploaded_file is None:
        raise ValidationError("No image file was provided.")

    max_bytes = getattr(settings, "MAX_IMAGE_UPLOAD_BYTES", 10 * 1024 * 1024)
    if uploaded_file.size <= 0:
        raise ValidationError("Uploaded image file is empty.")
    if uploaded_file.size > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise ValidationError(f"Image size cannot exceed {max_mb} MB.")

    ext = Path(uploaded_file.name or "").suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_IMAGE_EXTENSIONS))
        raise ValidationError(f"Unsupported image extension '{ext}'. Allowed: {allowed}.")

    # Verify image structure & magic bytes with Pillow (blocks SVG/HTML/executable spoofing)
    pos = uploaded_file.tell()
    try:
        img = Image.open(uploaded_file)
        fmt = (img.format or "").upper()
        img.verify()
        if fmt not in ALLOWED_IMAGE_FORMATS:
            raise ValidationError(f"Unsupported or unsafe image format '{fmt}'.")
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValidationError("Corrupted or invalid image file.") from exc
    finally:
        uploaded_file.seek(pos)


def validate_uploaded_video(uploaded_file) -> None:
    if uploaded_file is None:
        raise ValidationError("No video file was provided.")

    max_bytes = getattr(settings, "MAX_VIDEO_UPLOAD_BYTES", 50 * 1024 * 1024)
    if uploaded_file.size <= 0:
        raise ValidationError("Uploaded video file is empty.")
    if uploaded_file.size > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise ValidationError(f"Video size cannot exceed {max_mb} MB.")

    ext = Path(uploaded_file.name or "").suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_VIDEO_EXTENSIONS))
        raise ValidationError(f"Unsupported video extension '{ext}'. Allowed: {allowed}.")

    content_type = (getattr(uploaded_file, "content_type", "") or "").lower()
    if content_type and content_type not in ALLOWED_VIDEO_CONTENT_TYPES:
        raise ValidationError(f"Unsupported video MIME type '{content_type}'.")

    pos = uploaded_file.tell()
    try:
        header = uploaded_file.read(16)
    finally:
        uploaded_file.seek(pos)

    is_mp4 = len(header) >= 8 and header[4:8] == b"ftyp"
    is_webm = header.startswith(b"\x1a\x45\xdf\xa3")
    if not (is_mp4 or is_webm):
        raise ValidationError("Invalid video signature. Only genuine MP4 and WebM videos are allowed.")
