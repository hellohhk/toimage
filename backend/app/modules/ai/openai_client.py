"""
OpenAI image generation client.

Wraps the official openai Python SDK and provides a clean interface
decoupled from the REST layer.  Swap the underlying model or SDK by
replacing the implementation of this module.

Logging: all OpenAI calls are timed (elapsed_ms), but the API key
and full prompt are NEVER logged.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import status
from openai import OpenAI
from openai._exceptions import APIError as OpenAIAPIError, RateLimitError as OpenAIRateLimitError
from openai.types.images_response import ImagesResponse

from app.core.config import get_settings
from app.core.exceptions import AppException, openai_api_error, openai_rate_limited
from app.core.logging import Timer, get_logger
from app.modules.admin.configs.runtime import load_image_model_runtime_config
from app.modules.admin.configs.url_utils import normalize_openai_compatible_base_url

logger = get_logger(__name__)
settings = get_settings()

# ─── Settings shortcut ────────────────────────────────────────────────────────────

# ─── Data classes ──────────────────────────────────────────────────────────────

IMAGE_MIME_TYPE = {
    "png": "image/png",
    "jpeg": "image/jpeg",
    "jpg": "image/jpeg",
    "webp": "image/webp",
}

IMAGE_MODEL_DISABLED = "IMAGE_MODEL_DISABLED"
IMAGE_MODEL_API_KEY_MISSING = "IMAGE_MODEL_API_KEY_MISSING"
IMAGE_MODEL_BASE_URL_MISSING = "IMAGE_MODEL_BASE_URL_MISSING"
IMAGE_MODEL_MISSING = "IMAGE_MODEL_MISSING"


@dataclass
class ImageResult:
    """Unified result type returned by every generation method."""

    images: list[dict[str, Any]] = field(default_factory=list)
    """Each dict contains ``bytes`` (raw image bytes) and ``mime_type``."""

    usage: dict[str, Any] = field(default_factory=dict)
    """API usage metadata (prompt_tokens, completion_tokens, etc.)."""

    request_id: str | None = None
    """OpenAI request ID for tracing / support."""

    elapsed_ms: float = 0.0
    """Time spent in the OpenAI API call."""


# ─── OpenAI Client ──────────────────────────────────────────────────────────────


class OpenAIImageClient:
    """
    Thin client over the OpenAI Images API (gpt-image-2).

    All four generation modes share the same output contract
    (:class:`ImageResult`) so callers in the worker layer never need to
    know which API endpoint was used.
    """

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        timeout_seconds: int | None = None,
    ) -> None:
        use_runtime_config = api_key is None and model is None and base_url is None
        if use_runtime_config:
            runtime = load_image_model_runtime_config()
            if runtime is None:
                raise AppException(IMAGE_MODEL_DISABLED, "Image model config is not configured", status.HTTP_500_INTERNAL_SERVER_ERROR)
            if not runtime.enabled:
                raise AppException(IMAGE_MODEL_DISABLED, "Image model config is disabled", status.HTTP_500_INTERNAL_SERVER_ERROR)
            self._api_key = runtime.api_key
            self._base_url = normalize_openai_compatible_base_url(runtime.base_url) or None
            self._model = runtime.model
            self._timeout_seconds = runtime.timeout_seconds
        else:
            self._api_key = api_key or settings.openai_api_key
            self._base_url = normalize_openai_compatible_base_url(base_url or settings.openai_base_url) or None
            self._model = model or settings.openai_image_model
            self._timeout_seconds = timeout_seconds

        if not self._api_key:
            raise AppException(IMAGE_MODEL_API_KEY_MISSING, "Image model API key is missing", status.HTTP_500_INTERNAL_SERVER_ERROR)
        if not self._base_url:
            raise AppException(IMAGE_MODEL_BASE_URL_MISSING, "Image model base URL is missing", status.HTTP_500_INTERNAL_SERVER_ERROR)
        if not self._model:
            raise AppException(IMAGE_MODEL_MISSING, "Image model name is missing", status.HTTP_500_INTERNAL_SERVER_ERROR)

        client_kwargs: dict[str, Any] = {
            "api_key": self._api_key,
            "base_url": self._base_url,
        }
        if self._timeout_seconds:
            client_kwargs["timeout"] = self._timeout_seconds
        self._client = OpenAI(**client_kwargs)

    # ── Internal helpers ─────────────────────────────────────────────────────

    def _build_common_kwargs(
        self,
        prompt: str,
        image_size: str,
        quality: str,
        output_format: str,
        n: int,
        *,
        include_response_format: bool = True,
    ) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "model": self._model,
            "prompt": prompt,
            "n": n,
            "size": image_size,
            "quality": quality,
        }
        if include_response_format:
            kwargs["response_format"] = "b64_json"
        return kwargs

    def _build_edit_kwargs(
        self,
        prompt: str,
        image_size: str,
        quality: str,
        output_format: str,
        n: int,
    ) -> dict[str, Any]:
        kwargs = self._build_common_kwargs(
            prompt,
            image_size,
            quality,
            output_format,
            n,
        )
        # openai==1.54.5 does not expose ``quality`` on images.edit().
        # Keep forwarding it for OpenAI-compatible providers via extra_body
        # without tripping the local SDK method signature.
        kwargs.pop("quality", None)
        if quality:
            kwargs["extra_body"] = {"quality": quality}
        return kwargs

    def _parse_response(
        self,
        response: ImagesResponse,
        elapsed_ms: float,
    ) -> ImageResult:
        images: list[dict[str, Any]] = []
        usage: dict[str, Any] = {}
        request_id: str | None = getattr(response, "id", None)

        if response.data:
            for item in response.data:
                b64 = getattr(item, "b64_json", None) or ""
                raw_bytes = base64.b64decode(b64)
                mime = IMAGE_MIME_TYPE.get(
                    (getattr(item, "format", None) or "png").lower(),
                    "image/png",
                )
                images.append({"bytes": raw_bytes, "mime_type": mime})

            usage = {}
            if hasattr(response.data[0], "usage") and response.data[0].usage:
                u = response.data[0].usage
                usage = {
                    "prompt_tokens": getattr(u, "prompt_tokens", None),
                    "completion_tokens": getattr(u, "completion_tokens", None),
                }

        return ImageResult(
            images=images,
            usage=usage,
            request_id=request_id,
            elapsed_ms=elapsed_ms,
        )

    def _handle_api_error(self, exc: Exception) -> Exception:
        if isinstance(exc, OpenAIRateLimitError):
            retry_after = None
            headers = getattr(exc, "response", None) and getattr(exc.response, "headers", None)
            if headers:
                retry_after = headers.get("retry-after")
            raise openai_rate_limited(
                retry_after=int(retry_after) if retry_after else None,
            ) from exc

        if isinstance(exc, OpenAIAPIError):
            status_code = getattr(exc, "status_code", None)
            message = str(exc)
            if status_code == 400:
                raise AppException(
                    "OPENAI_INVALID_REQUEST",
                    f"OpenAI rejected the request: {message}",
                    status.HTTP_400_BAD_REQUEST,
                ) from exc
            raise openai_api_error(message) from exc

        raise AppException(
            "OPENAI_UNEXPECTED_ERROR",
            f"Unexpected OpenAI error: {type(exc).__name__}: {exc}",
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        ) from exc

    def _log_call(
        self,
        method: str,
        model: str,
        n: int,
        elapsed_ms: float,
        request_id: str | None = None,
        error: str | None = None,
    ) -> None:
        """Log an OpenAI call with timing. Never logs the prompt or API key."""
        log = logger.info if not error else logger.warning
        fields = {
            "method": method,
            "model": model,
            "n": n,
            "elapsed_ms": round(elapsed_ms, 1),
            "openai_request_id": request_id,
        }
        if error:
            fields["error"] = error
        log("openai_call", **fields)

    # ── Public API ───────────────────────────────────────────────────────

    def generate_text_to_image(
        self,
        prompt: str,
        *,
        image_size: str = "1024x1024",
        quality: str = "high",
        output_format: str = "png",
        result_count: int = 1,
        style_preset: str | None = None,
        negative_prompt: str | None = None,
    ) -> ImageResult:
        self._log_call(
            method="generate_text_to_image",
            model=self._model,
            n=result_count,
            elapsed_ms=0.0,
        )
        with Timer() as t:
            try:
                final_prompt = prompt
                if negative_prompt:
                    final_prompt = f"{prompt}\n\nAvoid: {negative_prompt}"
                kwargs = self._build_common_kwargs(
                    final_prompt, image_size, quality, output_format, result_count,
                )
                if style_preset:
                    kwargs["style"] = style_preset

                response = self._client.images.generate(**kwargs)
                return self._parse_response(response, t.ms)
            except Exception as exc:
                logger.warning(
                    "openai_call_failed",
                    method="generate_text_to_image",
                    model=self._model,
                    elapsed_ms=round(t.ms, 1),
                )
                raise self._handle_api_error(exc) from exc

    def generate_image_to_image(
        self,
        prompt: str,
        input_image_path: str | Path,
        *,
        image_size: str = "1024x1024",
        quality: str = "high",
        output_format: str = "png",
        result_count: int = 1,
        reference_strength: float = 0.75,
    ) -> ImageResult:
        self._log_call(
            method="generate_image_to_image",
            model=self._model,
            n=result_count,
            elapsed_ms=0.0,
        )
        with Timer() as t:
            try:
                kwargs = self._build_edit_kwargs(
                    prompt, image_size, quality, output_format, result_count,
                )
                kwargs["prompt"] = prompt

                with open(input_image_path, "rb") as image_file:
                    kwargs["image"] = image_file
                    response = self._client.images.edit(**kwargs)
                return self._parse_response(response, t.ms)
            except Exception as exc:
                logger.warning(
                    "openai_call_failed",
                    method="generate_image_to_image",
                    model=self._model,
                    elapsed_ms=round(t.ms, 1),
                )
                raise self._handle_api_error(exc) from exc

    def generate_multi_image_fusion(
        self,
        prompt: str,
        input_image_paths: list[str | Path],
        *,
        image_size: str = "1024x1024",
        quality: str = "high",
        output_format: str = "png",
        result_count: int = 1,
    ) -> ImageResult:
        self._log_call(
            method="generate_multi_image_fusion",
            model=self._model,
            n=result_count,
            elapsed_ms=0.0,
        )
        with Timer() as t:
            try:
                kwargs = self._build_edit_kwargs(
                    prompt, image_size, quality, output_format, result_count,
                )

                files = []
                try:
                    files = [open(str(p), "rb") for p in input_image_paths]
                    kwargs["images"] = files
                    response = self._client.images.edit(**kwargs)
                finally:
                    for file_obj in files:
                        file_obj.close()
                return self._parse_response(response, t.ms)
            except Exception as exc:
                logger.warning(
                    "openai_call_failed",
                    method="generate_multi_image_fusion",
                    model=self._model,
                    elapsed_ms=round(t.ms, 1),
                )
                raise self._handle_api_error(exc) from exc

    def edit_image_with_mask(
        self,
        prompt: str,
        input_image_path: str | Path,
        mask_image_path: str | Path,
        *,
        image_size: str = "auto",
        quality: str = "high",
        output_format: str = "png",
        result_count: int = 1,
    ) -> ImageResult:
        self._log_call(
            method="edit_image_with_mask",
            model=self._model,
            n=result_count,
            elapsed_ms=0.0,
        )
        with Timer() as t:
            try:
                kwargs = self._build_edit_kwargs(
                    prompt, image_size, quality, output_format, result_count,
                )

                with (
                    open(str(input_image_path), "rb") as image_file,
                    open(str(mask_image_path), "rb") as mask_file,
                ):
                    kwargs["image"] = image_file
                    kwargs["mask"] = mask_file
                    response = self._client.images.edit(**kwargs)
                return self._parse_response(response, t.ms)
            except Exception as exc:
                logger.warning(
                    "openai_call_failed",
                    method="edit_image_with_mask",
                    model=self._model,
                    elapsed_ms=round(t.ms, 1),
                )
                raise self._handle_api_error(exc) from exc


# ─── Module-level convenience singleton ─────────────────────────────────────────

_client: OpenAIImageClient | None = None


def get_openai_client() -> OpenAIImageClient:
    global _client
    if _client is None:
        _client = OpenAIImageClient()
    return _client
