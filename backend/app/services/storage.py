import hashlib
import re
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException, status

from app.config import get_settings

settings = get_settings()

ALLOWED_TYPES = {
    ".pdf": ("application/pdf", b"%PDF-"),
    ".png": ("image/png", b"\x89PNG\r\n\x1a\n"),
    ".jpg": ("image/jpeg", b"\xff\xd8\xff"),
    ".jpeg": ("image/jpeg", b"\xff\xd8\xff"),
}


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sanitize_filename(filename: str) -> str:
    name = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
    return cleaned or "document"


def validate_upload_bytes(filename: str, data: bytes) -> tuple[str, str]:
    """Validate file extension, size, and magic bytes. Returns (safe_name, content_type)."""
    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File '{filename}' is empty (0 bytes)",
        )

    max_bytes = settings.MAX_FILE_SIZE_MB * 1024 * 1024
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File '{filename}' exceeds max size of {settings.MAX_FILE_SIZE_MB} MB",
        )

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported file type '{ext}' for '{filename}'. Allowed: PDF, PNG, JPEG.",
        )

    content_type, magic = ALLOWED_TYPES[ext]
    if not data.startswith(magic):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File '{filename}' content does not match {ext.upper()} format",
        )

    return sanitize_filename(filename), content_type


def save_document_file(
    firm_id: UUID, client_id: UUID, document_id: UUID, safe_name: str, data: bytes
) -> str:
    target_dir = Path(settings.STORAGE_DIR) / str(firm_id) / str(client_id)
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / f"{document_id}_{safe_name}"
    target_path.write_bytes(data)
    return str(target_path)
