"""Grsai gpt-image-2 backup image generation adapter."""

from __future__ import annotations

import base64
import mimetypes
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
from fastapi import status

from app.core.exceptions import AppException
from app.core.logging import Timer, get_logger
from app.modules.admin.configs.runtime import load_image_model_runtime_config
from app.modules.admin.configs.secure_schemas import ImageModelInternalConfig
from app.modules.admin.configs.url_utils import normalize_grsai_base_url
from app.modules.ai.openai_client import ImageResult

logger = get_logger(__name__)

BACKUP_PROVIDER = "backup_grsai_gpt_image_2"
BACKUP_IMAGE_MODEL_DISABLED = "BACKUP_IMAGE_MODEL_DISABLED"
BACKUP_IMAGE_MODEL_BASE_URL_MISSING = "BACKUP_IMAGE_MODEL_BASE_URL_MISSING"
BACKUP_IMAGE_MODEL_API_KEY_MISSING = "BACKUP_IMAGE_MODEL_API_KEY_MISSING"
BACKUP_IMAGE_MODEL_MISSING = "BACKUP_IMAGE_MODEL_MISSING"
BACKUP_IMAGE_MODEL_API_ERROR = "BACKUP_IMAGE_MODEL_API_ERROR"
BACKUP_IMAGE_MODEL_CONTENT_VIOLATION = "BACKUP_IMAGE_MODEL_CONTENT_VIOLATION"
BACKUP_IMAGE_MODEL_EMPTY_RESULTS = "BACKUP_IMAGE_MODEL_EMPTY_RESULTS"

_RETRYABLE_KEYWORDS = (
    "excessive system load",
    "server is overloaded",
    "server overloaded",
    "temporarily unavailable",
    "timeout",
    "timed out",
    "connection error",
    "connection reset",
    "rate limit",
    "rate limited",
    "429",
    "500",
    "502",
    "503",
    "504",
)

_NON_RETRYABLE_KEYWORDS = (
    "content_policy_violation",
    "content policy",
    "violation",
    "invalid_request_error",
    "invalid request",
    "invalid api key",
    "incorrect api key",
    "api key is missing",
    "insufficient quota",
    "billing",
    "余额不足",
    "参数错误",
    "图片格式错误",
    "prompt 违规",
    "内容违规",
)

_NON_RETRYABLE_CODES = {
    "OPENAI_INVALID_REQUEST",
    "IMAGE_MODEL_API_KEY_MISSING",
    "IMAGE_MODEL_BASE_URL_MISSING",
    "IMAGE_MODEL_MISSING",
    "IMAGE_MODEL_DISABLED",
    "BACKUP_IMAGE_MODEL_CONTENT_VIOLATION",
    "INSUFFICIENT_CREDITS",
}

_RETRYABLE_CODES = {
    "OPENAI_TIMEOUT",
    "OPENAI_RATE_LIMITED",
    "OPENAI_API_ERROR",
    "JOB_TASK_TIMEOUT",
}


def should_failover(error: Exception) -> bool:
    code = getattr(error, "code", "")
    message = str(error).lower()
    if code in _NON_RETRYABLE_CODES:
        return False
    if any(keyword in message for keyword in _NON_RETRYABLE_KEYWORDS):
        return False
    if code in _RETRYABLE_CODES:
        return True

    status_code = getattr(error, "status_code", None)
    if status_code in {429, 500, 502, 503, 504}:
        return True
    if status_code in {400, 401, 402, 403, 404, 422}:
        return False

    return any(keyword in message for keyword in _RETRYABLE_KEYWORDS)


def _backup_endpoint(base_url: str) -> str:
    return f"{normalize_grsai_base_url(base_url).rstrip('/')}/v1/api/generate"


def _image_file_to_base64(path: str | Path) -> str:
    return base64.b64encode(Path(path).read_bytes()).decode("ascii")


def _mime_type_from_response(url: str, response: httpx.Response) -> str:
    content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type.startswith("image/"):
        return content_type
    guessed, _ = mimetypes.guess_type(urlsplit(url).path)
    return guessed or "image/png"


class GrsaiImageBackupClient:
    """Synchronous adapter for Grsai's non-OpenAI image generation API."""

    def __init__(self, config: ImageModelInternalConfig | None = None) -> None:
        runtime = config or load_image_model_runtime_config()
        if runtime is None or not runtime.backup_image_model_enabled:
            raise AppException(
                BACKUP_IMAGE_MODEL_DISABLED,
                "Backup image model config is disabled",
                status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        if not runtime.backup_image_model_base_url:
            raise AppException(
                BACKUP_IMAGE_MODEL_BASE_URL_MISSING,
                "Backup image model base URL is missing",
                status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        if not runtime.backup_image_model_api_key:
            raise AppException(
                BACKUP_IMAGE_MODEL_API_KEY_MISSING,
                "Backup image model API key is missing",
                status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        if not runtime.backup_image_model_name:
            raise AppException(
                BACKUP_IMAGE_MODEL_MISSING,
                "Backup image model name is missing",
                status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        self._base_url = normalize_grsai_base_url(runtime.backup_image_model_base_url)
        self._api_key = runtime.backup_image_model_api_key
        self._model = runtime.backup_image_model_name
        self._reply_type = runtime.backup_image_model_reply_type or "json"
        self._timeout_seconds = runtime.timeout_seconds or 180

    @property
    def model(self) -> str:
        return self._model

    @property
    def provider(self) -> str:
        return BACKUP_PROVIDER

    def generate(
        self,
        *,
        prompt: str,
        image_paths: list[str | Path] | None = None,
        aspect_ratio: str = "1024x1024",
        result_count: int = 1,
    ) -> ImageResult:
        requested_count = max(1, int(result_count or 1))
        image_inputs = [_image_file_to_base64(path) for path in (image_paths or [])]
        collected_urls: list[str] = []
        task_ids: list[str] = []

        with Timer() as timer:
            for _ in range(requested_count):
                urls, task_id = self._generate_once(
                    prompt=prompt,
                    images=image_inputs,
                    aspect_ratio=aspect_ratio or "1024x1024",
                )
                collected_urls.extend(urls)
                if task_id:
                    task_ids.append(task_id)
                if len(collected_urls) >= requested_count:
                    break

            if len(collected_urls) < requested_count:
                raise AppException(
                    BACKUP_IMAGE_MODEL_EMPTY_RESULTS,
                    "Backup provider returned fewer images than requested",
                    status.HTTP_502_BAD_GATEWAY,
                )

            images = self._download_result_images(collected_urls[:requested_count])

        return ImageResult(
            images=images,
            usage={
                "provider": BACKUP_PROVIDER,
                "task_ids": task_ids,
                "source_urls": collected_urls[:requested_count],
            },
            request_id=task_ids[0] if task_ids else None,
            elapsed_ms=timer.ms,
            provider=BACKUP_PROVIDER,
        )

    def _generate_once(
        self,
        *,
        prompt: str,
        images: list[str],
        aspect_ratio: str,
    ) -> tuple[list[str], str | None]:
        endpoint = _backup_endpoint(self._base_url)
        payload = {
            "model": self._model,
            "prompt": prompt,
            "images": images,
            "aspectRatio": aspect_ratio,
            "replyType": self._reply_type,
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        try:
            with httpx.Client(timeout=self._timeout_seconds) as client:
                response = client.post(endpoint, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise AppException(
                BACKUP_IMAGE_MODEL_API_ERROR,
                "Backup provider request timed out",
                status.HTTP_504_GATEWAY_TIMEOUT,
            ) from exc
        except httpx.RequestError as exc:
            raise AppException(
                BACKUP_IMAGE_MODEL_API_ERROR,
                f"Backup provider connection error: {type(exc).__name__}",
                status.HTTP_502_BAD_GATEWAY,
            ) from exc

        data = self._json_response(response)
        provider_status = str(data.get("status", "")).lower()
        task_id = data.get("id")

        logger.info(
            "backup_image_model_response",
            provider=BACKUP_PROVIDER,
            status=provider_status,
            task_id=task_id,
            http_status=response.status_code,
        )

        if response.status_code == 200 and provider_status == "succeeded":
            results = data.get("results") or []
            urls = [
                item.get("url")
                for item in results
                if isinstance(item, dict) and item.get("url")
            ]
            if not urls:
                raise AppException(
                    BACKUP_IMAGE_MODEL_EMPTY_RESULTS,
                    "Backup provider succeeded but returned empty results",
                    status.HTTP_502_BAD_GATEWAY,
                )
            return urls, str(task_id) if task_id else None

        message = str(data.get("error") or data.get("message") or "Backup provider generate failed")
        if provider_status == "violation":
            raise AppException(
                BACKUP_IMAGE_MODEL_CONTENT_VIOLATION,
                message,
                status.HTTP_400_BAD_REQUEST,
            )
        if provider_status == "running":
            raise AppException(
                BACKUP_IMAGE_MODEL_API_ERROR,
                "Backup provider returned running status for synchronous json reply",
                status.HTTP_502_BAD_GATEWAY,
            )
        raise AppException(
            BACKUP_IMAGE_MODEL_API_ERROR,
            message,
            status.HTTP_502_BAD_GATEWAY,
        )

    def _json_response(self, response: httpx.Response) -> dict[str, Any]:
        try:
            data = response.json()
        except ValueError as exc:
            raise AppException(
                BACKUP_IMAGE_MODEL_API_ERROR,
                f"Backup provider returned non-JSON response: HTTP {response.status_code}",
                status.HTTP_502_BAD_GATEWAY,
            ) from exc
        if not isinstance(data, dict):
            raise AppException(
                BACKUP_IMAGE_MODEL_API_ERROR,
                "Backup provider returned invalid JSON payload",
                status.HTTP_502_BAD_GATEWAY,
            )
        return data

    def _download_result_images(self, urls: list[str]) -> list[dict[str, Any]]:
        images: list[dict[str, Any]] = []
        try:
            with httpx.Client(timeout=self._timeout_seconds) as client:
                for url in urls:
                    response = client.get(url)
                    response.raise_for_status()
                    images.append({
                        "bytes": response.content,
                        "mime_type": _mime_type_from_response(url, response),
                    })
        except httpx.HTTPError as exc:
            raise AppException(
                BACKUP_IMAGE_MODEL_API_ERROR,
                f"Backup provider result download failed: {type(exc).__name__}",
                status.HTTP_502_BAD_GATEWAY,
            ) from exc
        return images
