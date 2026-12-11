import asyncio
import io
import logging
from pathlib import Path
from typing import Protocol

from estateiq_common.errors import AppError
from PIL import Image, UnidentifiedImageError

from app.config import Settings

log = logging.getLogger("storage")

ALLOWED_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}


class StorageBackend(Protocol):
    async def save(self, key: str, data: bytes, content_type: str) -> str: ...
    async def delete(self, key: str) -> None: ...


class LocalStorage:
    def __init__(self, root: str, base_url: str) -> None:
        self.root = Path(root).resolve()
        self.base_url = base_url.rstrip("/")
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if self.root not in path.parents:
            raise AppError("Invalid storage key")
        return path

    async def save(self, key: str, data: bytes, content_type: str) -> str:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(path.write_bytes, data)
        return f"{self.base_url}/{key}"

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self._path(key).unlink, True)


class S3Storage:
    """S3-compatible storage (MinIO in development)."""

    def __init__(self, settings: Settings) -> None:
        import boto3  # only needed (and only loaded) when the S3 backend is selected
        from botocore.config import Config

        self.bucket = settings.s3_bucket
        self.public_base = settings.s3_public_base_url.rstrip("/")
        self.client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
            config=Config(signature_version="s3v4", connect_timeout=3, read_timeout=10, retries={"max_attempts": 2}),
        )

    async def save(self, key: str, data: bytes, content_type: str) -> str:
        await asyncio.to_thread(
            self.client.put_object, Bucket=self.bucket, Key=key, Body=data, ContentType=content_type
        )
        return f"{self.public_base}/{key}"

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self.client.delete_object, Bucket=self.bucket, Key=key)


def build_storage(settings: Settings) -> StorageBackend:
    if settings.storage_backend == "s3":
        return S3Storage(settings)
    return LocalStorage(settings.media_root, settings.media_base_url)


def validate_image(data: bytes, declared_type: str | None, max_bytes: int) -> tuple[str, str]:
    """Returns (content_type, extension). Never trusts the client-supplied filename."""
    if len(data) > max_bytes:
        raise AppError(f"Image exceeds the {max_bytes // 1_000_000} MB limit", code="file_too_large")
    if declared_type not in ALLOWED_TYPES:
        raise AppError("Only JPEG, PNG or WebP images are accepted", code="unsupported_media_type")
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
            detected = Image.MIME.get(img.format or "")
    except (UnidentifiedImageError, OSError) as exc:
        raise AppError("File is not a valid image", code="invalid_image") from exc
    if detected not in ALLOWED_TYPES:
        raise AppError("Only JPEG, PNG or WebP images are accepted", code="unsupported_media_type")
    return detected, ALLOWED_TYPES[detected]
