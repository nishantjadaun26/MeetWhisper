import os
import re
import shutil
import uuid
from abc import ABC, abstractmethod
from typing import Iterator, Optional, Tuple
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


class StorageBackend(ABC):
    @abstractmethod
    def persist_local_file(self, local_path: str, meeting_id: str, filename: str) -> str:
        """Persist a staged local file and return its canonical storage locator."""

    @abstractmethod
    def file_exists(self, locator: str) -> bool:
        """Return True if the stored file exists."""

    @abstractmethod
    def get_file_size(self, locator: str) -> int:
        """Return byte length of the stored file."""

    @abstractmethod
    def iter_range(self, locator: str, start: int, end: int, chunk_size: int = 8192) -> Iterator[bytes]:
        """Yield bytes from [start, end] inclusive."""

    @abstractmethod
    def ensure_local_copy(self, locator: str, meeting_id: str) -> str:
        """Return a local filesystem path for ML/ffmpeg processing."""

    @abstractmethod
    def delete_meeting_files(self, meeting_id: str) -> bool:
        """Delete all files belonging to meeting_id."""

    @abstractmethod
    def get_presigned_url(self, locator: str, expires_in: int = 3600) -> Optional[str]:
        """Return a presigned URL if supported by backend, else None."""

    @abstractmethod
    def health_check(self) -> bool:
        """Verify storage backend is reachable/writable."""


class LocalStorageBackend(StorageBackend):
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

    def persist_local_file(self, local_path: str, meeting_id: str, filename: str) -> str:
        return local_path

    def file_exists(self, locator: str) -> bool:
        return bool(locator and os.path.exists(locator))

    def get_file_size(self, locator: str) -> int:
        return os.path.getsize(locator)

    def iter_range(self, locator: str, start: int, end: int, chunk_size: int = 8192) -> Iterator[bytes]:
        with open(locator, "rb") as f:
            f.seek(start)
            remaining = end - start + 1
            while remaining > 0:
                chunk = f.read(min(chunk_size, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    def ensure_local_copy(self, locator: str, meeting_id: str) -> str:
        return locator

    def delete_meeting_files(self, meeting_id: str) -> bool:
        safe_id = sanitize_filename(meeting_id)
        meeting_dir = os.path.abspath(os.path.join(self.base_dir, safe_id))
        if os.path.commonpath([meeting_dir, self.base_dir]) != self.base_dir:
            return False
        if os.path.exists(meeting_dir):
            shutil.rmtree(meeting_dir, ignore_errors=True)
            return True
        return False

    def get_presigned_url(self, locator: str, expires_in: int = 3600) -> Optional[str]:
        return None

    def health_check(self) -> bool:
        return os.path.isdir(self.base_dir) and os.access(self.base_dir, os.W_OK)


class S3StorageBackend(StorageBackend):
    def __init__(self, local_cache_dir: str = settings.UPLOAD_DIR):
        import boto3
        from botocore.config import Config

        self.bucket = settings.S3_BUCKET
        if not self.bucket:
            raise RuntimeError("S3_BUCKET must be configured when STORAGE_BACKEND=s3")
        self.local_cache = LocalStorageBackend(local_cache_dir)
        kwargs = {
            "region_name": settings.S3_REGION or "us-east-1",
            "config": Config(signature_version="s3v4"),
        }
        if settings.S3_ENDPOINT_URL:
            kwargs["endpoint_url"] = settings.S3_ENDPOINT_URL
        if settings.S3_ACCESS_KEY_ID and settings.S3_SECRET_ACCESS_KEY:
            kwargs["aws_access_key_id"] = settings.S3_ACCESS_KEY_ID
            kwargs["aws_secret_access_key"] = settings.S3_SECRET_ACCESS_KEY
        self.client = boto3.client("s3", **kwargs)

    @staticmethod
    def _key_from_locator(locator: str) -> str:
        if locator.startswith("s3://"):
            # s3://bucket/key -> key
            parts = locator[5:].split("/", 1)
            return parts[1] if len(parts) > 1 else ""
        return locator

    def persist_local_file(self, local_path: str, meeting_id: str, filename: str) -> str:
        safe_id = sanitize_filename(meeting_id)
        safe_name = sanitize_filename(filename)
        key = f"meetings/{safe_id}/{safe_name}"
        self.client.upload_file(local_path, self.bucket, key)
        return f"s3://{self.bucket}/{key}"

    def file_exists(self, locator: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=self._key_from_locator(locator))
            return True
        except Exception:
            return False

    def get_file_size(self, locator: str) -> int:
        head = self.client.head_object(Bucket=self.bucket, Key=self._key_from_locator(locator))
        return int(head["ContentLength"])

    def iter_range(self, locator: str, start: int, end: int, chunk_size: int = 65536) -> Iterator[bytes]:
        resp = self.client.get_object(
            Bucket=self.bucket,
            Key=self._key_from_locator(locator),
            Range=f"bytes={start}-{end}",
        )
        body = resp["Body"]
        for chunk in body.iter_chunks(chunk_size=chunk_size):
            if chunk:
                yield chunk

    def ensure_local_copy(self, locator: str, meeting_id: str) -> str:
        key = self._key_from_locator(locator)
        meeting_dir = self.local_cache.get_meeting_dir(meeting_id)
        dest = os.path.join(meeting_dir, sanitize_filename(os.path.basename(key)))
        if not os.path.exists(dest):
            self.client.download_file(self.bucket, key, dest)
        return dest

    def delete_meeting_files(self, meeting_id: str) -> bool:
        self.local_cache.delete_meeting_files(meeting_id)
        prefix = f"meetings/{sanitize_filename(meeting_id)}/"
        resp = self.client.list_objects_v2(Bucket=self.bucket, Prefix=prefix)
        objects = [{"Key": obj["Key"]} for obj in resp.get("Contents", [])]
        if objects:
            self.client.delete_objects(Bucket=self.bucket, Delete={"Objects": objects})
            return True
        return False

    def get_presigned_url(self, locator: str, expires_in: int = settings.S3_PRESIGNED_URL_TTL) -> Optional[str]:
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": self._key_from_locator(locator)},
            ExpiresIn=expires_in,
        )

    def health_check(self) -> bool:
        try:
            self.client.head_bucket(Bucket=self.bucket)
            return True
        except Exception:
            return False


class StorageService:
    def __init__(self, base_dir: str = settings.UPLOAD_DIR):
        self.local = LocalStorageBackend(base_dir=base_dir)
        backend_name = (settings.STORAGE_BACKEND or "local").strip().lower()
        if backend_name == "s3":
            self.backend: StorageBackend = S3StorageBackend(local_cache_dir=base_dir)
        else:
            self.backend = self.local

    @property
    def base_dir(self) -> str:
        return self.local.base_dir

    def get_meeting_dir(self, meeting_id: str) -> str:
        return self.local.get_meeting_dir(meeting_id)

    async def save_uploaded_file(self, upload_file: UploadFile, meeting_id: str) -> Tuple[str, int]:
        meeting_dir = self.get_meeting_dir(meeting_id)
        sanitized_filename = sanitize_filename(upload_file.filename)
        dest_path = os.path.abspath(os.path.join(meeting_dir, sanitized_filename))
        if os.path.commonpath([dest_path, meeting_dir]) != meeting_dir:
            raise ValueError("Path traversal detected in filename")

        size = 0
        with open(dest_path, "wb") as f:
            while chunk := await upload_file.read(1024 * 1024):
                f.write(chunk)
                size += len(chunk)

        return dest_path, size

    def persist_local_file(self, local_path: str, meeting_id: str, filename: str) -> str:
        return self.backend.persist_local_file(local_path, meeting_id, filename)

    def file_exists(self, locator: str) -> bool:
        return self.backend.file_exists(locator)

    def get_file_size(self, locator: str) -> int:
        return self.backend.get_file_size(locator)

    def iter_range(self, locator: str, start: int, end: int, chunk_size: int = 8192) -> Iterator[bytes]:
        return self.backend.iter_range(locator, start, end, chunk_size)

    def ensure_local_copy(self, locator: str, meeting_id: str) -> str:
        return self.backend.ensure_local_copy(locator, meeting_id)

    def delete_meeting_files(self, meeting_id: str) -> bool:
        local_deleted = self.local.delete_meeting_files(meeting_id)
        if self.backend is not self.local:
            return self.backend.delete_meeting_files(meeting_id) or local_deleted
        return local_deleted

    def get_presigned_url(self, locator: str, expires_in: int = settings.S3_PRESIGNED_URL_TTL) -> Optional[str]:
        return self.backend.get_presigned_url(locator, expires_in)

    def health_check(self) -> bool:
        return self.backend.health_check()


storage_service = StorageService()
