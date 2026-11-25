import os
import re
import shutil
import uuid
from typing import Optional, Tuple
from fastapi import UploadFile
from app.config import get_settings

settings = get_settings()

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(filename: Optional[str]) -> str:
    """Strip directory components, prevent traversal, and sanitize characters."""
    if not filename:
        return f"upload_{uuid.uuid4().hex[:8]}"

    cleaned = filename.replace("\x00", "").replace("\\", "/")
    base = os.path.basename(cleaned).strip()
    base = _SAFE_FILENAME_RE.sub("_", base).lstrip(".")
    if not base or base in (".", ".."):
        return f"upload_{uuid.uuid4().hex[:8]}"
    return base[:180]


class StorageService:
    def __init__(self, base_dir: str = settings.UPLOAD_DIR):
        self.base_dir = os.path.abspath(base_dir)
        os.makedirs(self.base_dir, exist_ok=True)

    def get_meeting_dir(self, meeting_id: str) -> str:
        safe_id = sanitize_filename(meeting_id)
        meeting_dir = os.path.abspath(os.path.join(self.base_dir, safe_id))
        if os.path.commonpath([meeting_dir, self.base_dir]) != self.base_dir:
            raise ValueError("Invalid meeting directory path")
        os.makedirs(meeting_dir, exist_ok=True)
        return meeting_dir

    async def save_uploaded_file(self, upload_file: UploadFile, meeting_id: str) -> Tuple[str, int]:
        meeting_dir = self.get_meeting_dir(meeting_id)
        sanitized_filename = sanitize_filename(upload_file.filename)
        dest_path = os.path.abspath(os.path.join(meeting_dir, sanitized_filename))
        if os.path.commonpath([dest_path, meeting_dir]) != meeting_dir:
            raise ValueError("Path traversal detected in filename")

        size = 0
        with open(dest_path, "wb") as f:
            while chunk := await upload_file.read(1024 * 1024):  # 1MB chunks
                f.write(chunk)
                size += len(chunk)

        return dest_path, size

    def delete_meeting_files(self, meeting_id: str) -> bool:
        safe_id = sanitize_filename(meeting_id)
        meeting_dir = os.path.abspath(os.path.join(self.base_dir, safe_id))
        if os.path.commonpath([meeting_dir, self.base_dir]) != self.base_dir:
            return False
        if os.path.exists(meeting_dir):
            shutil.rmtree(meeting_dir, ignore_errors=True)
            return True
        return False


storage_service = StorageService()
