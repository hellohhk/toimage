"""
Cloudflare R2 (S3-compatible) storage client.

All operations are timed and logged.  Timing logs include key, operation,
and elapsed_ms — never the actual file content or keys.
"""

from __future__ import annotations

import time

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from io import BytesIO
from typing import Optional

from app.core.config import get_settings
from app.core.logging import Timer, get_logger

logger = get_logger(__name__)
settings = get_settings()


class R2Storage:
    """Cloudflare R2 (S3-compatible) storage client with structured logging."""

    def __init__(self) -> None:
        self._client: Optional[boto3.Session] = None

    @property
    def client(self):
        if self._client is None:
            self._client = boto3.client(
                "s3",
                endpoint_url=f"https://{settings.r2_account_id}.r2.cloudflarestorage.com",
                aws_access_key_id=settings.r2_access_key_id,
                aws_secret_access_key=settings.r2_secret_access_key,
                config=Config(signature_version="s3v4"),
                region_name="auto",
            )
        return self._client

    # ── Internal timing helper ────────────────────────────────────────────────

    def _log_operation(
        self,
        operation: str,
        key: str,
        elapsed_ms: float,
        success: bool,
        error: str | None = None,
    ) -> None:
        """Log a storage operation with timing. Key is included; file content is not."""
        log = logger.info if success else logger.warning
        fields = {
            "operation": operation,
            "bucket": settings.r2_bucket,
            "key": key,
            "elapsed_ms": round(elapsed_ms, 1),
        }
        if error:
            fields["error"] = error
        log("r2_operation", **fields)

    # ── Public API ─────────────────────────────────────────────────────────

    def generate_upload_url(
        self,
        key: str,
        content_type: str = "image/png",
        expires_in: int = 3600,
    ) -> str:
        """Generate a presigned URL for direct upload to R2."""
        with Timer() as t:
            url = self.client.generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": settings.r2_bucket,
                    "Key": key,
                    "ContentType": content_type,
                },
                ExpiresIn=expires_in,
            )
        self._log_operation("generate_upload_url", key, t.ms, True)
        return url

    def generate_download_url(self, key: str, expires_in: int = 3600) -> str:
        """Generate a presigned URL for downloading from R2."""
        with Timer() as t:
            url = self.client.generate_presigned_url(
                "get_object",
                Params={
                    "Bucket": settings.r2_bucket,
                    "Key": key,
                },
                ExpiresIn=expires_in,
            )
        self._log_operation("generate_download_url", key, t.ms, True)
        return url

    def get_public_url(self, key: str) -> str:
        """Get the public URL for a stored object."""
        return f"{settings.r2_public_base_url}/{key}"

    def delete_object(self, key: str) -> bool:
        """Delete an object from R2."""
        with Timer() as t:
            try:
                self.client.delete_object(Bucket=settings.r2_bucket, Key=key)
                success = True
                error = None
            except ClientError as e:
                success = False
                error = e.response["Error"]["Code"]
        self._log_operation("delete_object", key, t.ms, success, error)
        return success

    def object_exists(self, key: str) -> bool:
        """Check if an object exists in R2."""
        with Timer() as t:
            try:
                self.client.head_object(Bucket=settings.r2_bucket, Key=key)
                success = True
                error = None
            except ClientError as e:
                success = False
                error = e.response["Error"]["Code"]
        self._log_operation("head_object", key, t.ms, success, error)
        return success

    def upload_bytes(
        self,
        data: bytes,
        key: str,
        content_type: str = "image/png",
    ) -> str:
        """Upload raw bytes to R2 and return the public URL."""
        size_kb = len(data) / 1024.0
        with Timer() as t:
            buffer = BytesIO(data)
            self.client.upload_fileobj(
                buffer,
                Bucket=settings.r2_bucket,
                Key=key,
                ExtraArgs={"ContentType": content_type},
            )
        logger.info(
            "r2_upload",
            operation="upload_bytes",
            key=key,
            bucket=settings.r2_bucket,
            size_kb=round(size_kb, 1),
            elapsed_ms=round(t.ms, 1),
        )
        return self.get_public_url(key)

    def download_bytes(self, key: str) -> bytes:
        """Download an object from R2 and return raw bytes."""
        with Timer() as t:
            buffer = BytesIO()
            self.client.download_fileobj(settings.r2_bucket, key, buffer)
            data = buffer.getvalue()
        logger.info(
            "r2_download",
            operation="download_bytes",
            key=key,
            bucket=settings.r2_bucket,
            size_kb=round(len(data) / 1024.0, 1),
            elapsed_ms=round(t.ms, 1),
        )
        return data

    @staticmethod
    def generate_result_key(user_id: str, job_id: str, index: int, fmt: str = "png") -> str:
        """Storage key for a generated result image."""
        return f"users/{user_id}/result/{job_id}/{index}.{fmt}"

    @staticmethod
    def generate_storage_key(user_id: str, asset_id: str, filename: str, prefix: str) -> str:
        """Generate a storage key for a user asset."""
        ext = filename.split(".")[-1] if "." in filename else "png"
        return f"users/{user_id}/{prefix}/{asset_id}.{ext}"


r2_storage = R2Storage()
