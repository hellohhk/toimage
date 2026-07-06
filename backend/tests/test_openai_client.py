"""
Unit tests for app.modules.ai.openai_client.

Run with: pytest tests/test_openai_client.py -v
"""

import base64
import io
import time
from unittest.mock import MagicMock, patch

import httpx
import pytest

from app.modules.ai.openai_client import (
    IMAGE_MIME_TYPE,
    OPENAI_SDK_MAX_RETRIES,
    ImageResult,
    OpenAIImageClient,
    get_openai_client,
)


# ─── Fixtures ────────────────────────────────────────────────────────────────────

@pytest.fixture
def mock_settings():
    """Override settings so we don't need real env vars."""
    with patch("app.modules.ai.openai_client.get_settings") as mock_get_settings:
        settings = MagicMock()
        settings.openai_api_key = "sk-test-key"
        settings.openai_image_model = "gpt-image-2"
        mock_get_settings.return_value = settings
        yield settings


@pytest.fixture
def mock_openai_client(mock_settings):
    """OpenAIImageClient with a mocked underlying client."""
    with patch("app.modules.ai.openai_client.OpenAI") as MockOpenAI:
        mock_instance = MagicMock()
        MockOpenAI.return_value = mock_instance
        client = OpenAIImageClient(api_key="sk-test-key", model="gpt-image-2")
        yield client, mock_instance


def _fake_image_bytes(width=16, height=16) -> bytes:
    """Minimal valid PNG bytes (1x1 transparent pixel)."""
    import struct
    # PNG signature + minimal IHDR + IDAT + IEND
    signature = b"\x89PNG\r\n\x1a\n"
    ihdr = (
        b"\x00\x00\x00\r"          # length
        b"IHDR"                     # type
        b"\x00\x00\x00\x01"        # width = 1
        b"\x00\x00\x00\x01"        # height = 1
        b"\x08"                     # bit depth
        b"\x06"                     # color type (RGBA)
        b"\x00"                     # compression
        b"\x00"                     # filter
        b"\x00"                     # interlace
        b"\x1f\x15\xb4\xbf"        # CRC
    )
    idat = (
        b"\x00\x00\x00\r"          # length
        b"IDAT"                     # type
        b"\x08\x1dci\x00\x00\x00"  # zlib header + minimal data
        b"\x00\x00\x00\x00"        # end marker
        b"\x49\x45\x4e\x44\xae\x42\x60\x82"  # IEND + CRC
    )
    return signature + ihdr + idat


def _mock_images_response(b64_data: str, *, n: int = 1) -> MagicMock:
    """Build a fake OpenAI ImagesResponse with ``n`` images."""
    mock_item = MagicMock()
    mock_item.b64_json = b64_data
    mock_item.format = "png"
    mock_item.usage = MagicMock(prompt_tokens=10, completion_tokens=5)

    mock_response = MagicMock()
    mock_response.data = [mock_item for _ in range(n)]
    return mock_response


# ─── ImageResult dataclass ──────────────────────────────────────────────────────

class TestImageResult:
    def test_default_fields(self):
        r = ImageResult()
        assert r.images == []
        assert r.usage == {}
        assert r.request_id is None

    def test_with_data(self):
        b64 = base64.b64encode(b"fake-bytes").decode()
        r = ImageResult(
            images=[{"bytes": b"raw", "mime_type": "image/png"}],
            usage={"prompt_tokens": 42},
            request_id="req-123",
        )
        assert len(r.images) == 1
        assert r.images[0]["bytes"] == b"raw"
        assert r.usage["prompt_tokens"] == 42
        assert r.request_id == "req-123"


# ─── OpenAIImageClient construction ─────────────────────────────────────────────

class TestClientConstruction:
    def test_default_model_from_runtime_config(self, mock_settings):
        runtime = MagicMock(
            enabled=True,
            api_key="sk-runtime",
            base_url="https://runtime.example/v1",
            model="gpt-image-2",
            timeout_seconds=120,
        )
        with patch("app.modules.ai.openai_client.load_image_model_runtime_config", return_value=runtime), \
             patch("app.modules.ai.openai_client.OpenAI"):
            client = OpenAIImageClient()
            assert client._model == "gpt-image-2"

    def test_explicit_api_key_and_model(self):
        with patch("app.modules.ai.openai_client.OpenAI"), \
             patch("app.modules.ai.openai_client.get_settings") as mock_gs:
            mock_gs.return_value = MagicMock(openai_api_key="", openai_image_model="")
            client = OpenAIImageClient(api_key="sk-xxx", model="gpt-neo")
            assert client._api_key == "sk-xxx"
            assert client._model == "gpt-neo"

    def test_openai_client_initialized(self, mock_settings):
        with patch("app.modules.ai.openai_client.OpenAI") as MockOpenAI:
            OpenAIImageClient(api_key="sk-test")
            MockOpenAI.assert_called_once()
            assert MockOpenAI.call_args.kwargs["api_key"] == "sk-test"
            assert MockOpenAI.call_args.kwargs["max_retries"] == OPENAI_SDK_MAX_RETRIES == 0
            assert "base_url" in MockOpenAI.call_args.kwargs

    def test_runtime_config_from_admin_config_is_used(self, mock_settings):
        runtime = MagicMock(
            enabled=True,
            api_key="sk-runtime",
            base_url="https://runtime.example/v1",
            model="gpt-image-2-runtime",
            timeout_seconds=77,
        )
        with patch("app.modules.ai.openai_client.load_image_model_runtime_config", return_value=runtime), \
             patch("app.modules.ai.openai_client.OpenAI") as MockOpenAI:
            client = OpenAIImageClient()

        assert client._api_key == "sk-runtime"
        assert client._base_url == "https://runtime.example/v1"
        assert client._model == "gpt-image-2-runtime"
        assert MockOpenAI.call_args.kwargs["timeout"] == 77

    def test_root_runtime_base_url_adds_openai_v1_path(self, mock_settings):
        runtime = MagicMock(
            enabled=True,
            api_key="sk-runtime",
            base_url="https://runtime.example",
            model="gpt-image-2",
            timeout_seconds=120,
        )
        with patch("app.modules.ai.openai_client.load_image_model_runtime_config", return_value=runtime), \
             patch("app.modules.ai.openai_client.OpenAI") as MockOpenAI:
            client = OpenAIImageClient()

        assert client._base_url == "https://runtime.example/v1"
        assert MockOpenAI.call_args.kwargs["base_url"] == "https://runtime.example/v1"

    def test_custom_runtime_base_url_path_is_preserved(self, mock_settings):
        runtime = MagicMock(
            enabled=True,
            api_key="sk-runtime",
            base_url="https://runtime.example/openai/v1/",
            model="gpt-image-2",
            timeout_seconds=120,
        )
        with patch("app.modules.ai.openai_client.load_image_model_runtime_config", return_value=runtime), \
             patch("app.modules.ai.openai_client.OpenAI") as MockOpenAI:
            client = OpenAIImageClient()

        assert client._base_url == "https://runtime.example/openai/v1"
        assert MockOpenAI.call_args.kwargs["base_url"] == "https://runtime.example/openai/v1"

    def test_root_explicit_base_url_adds_openai_v1_path(self):
        with patch("app.modules.ai.openai_client.OpenAI") as MockOpenAI:
            client = OpenAIImageClient(
                api_key="sk-test",
                model="gpt-image-2",
                base_url="https://runtime.example/",
            )

        assert client._base_url == "https://runtime.example/v1"
        assert MockOpenAI.call_args.kwargs["base_url"] == "https://runtime.example/v1"

    def test_runtime_config_missing_api_key_fails(self, mock_settings):
        runtime = MagicMock(
            enabled=True,
            api_key="",
            base_url="https://runtime.example/v1",
            model="gpt-image-2",
            timeout_seconds=120,
        )
        with patch("app.modules.ai.openai_client.load_image_model_runtime_config", return_value=runtime), \
             patch("app.modules.ai.openai_client.OpenAI"):
            with pytest.raises(Exception) as exc_info:
                OpenAIImageClient()
        assert exc_info.value.code == "IMAGE_MODEL_API_KEY_MISSING"


# ─── generate_text_to_image ────────────────────────────────────────────────────

class TestTextToImage:
    def test_basic_call(self, mock_openai_client):
        client, mock_oc = mock_openai_client
        b64 = base64.b64encode(b"result-image").decode()
        mock_oc.images.generate.return_value = _mock_images_response(b64)

        result = client.generate_text_to_image("a sunset")

        mock_oc.images.generate.assert_called_once()
        call_kwargs = mock_oc.images.generate.call_args.kwargs
        assert call_kwargs["model"] == "gpt-image-2"
        assert call_kwargs["prompt"] == "a sunset"
        assert call_kwargs["n"] == 1
        assert call_kwargs["response_format"] == "b64_json"

    def test_style_preset_injected(self, mock_openai_client):
        client, mock_oc = mock_openai_client
        mock_oc.images.generate.return_value = _mock_images_response(
            base64.b64encode(b"x").decode()
        )

        client.generate_text_to_image("a cat", style_preset="photorealistic")

        assert mock_oc.images.generate.call_args.kwargs.get("style") == "photorealistic"

    def test_style_preset_not_sent_when_none(self, mock_openai_client):
        client, mock_oc = mock_openai_client
        mock_oc.images.generate.return_value = _mock_images_response(
            base64.b64encode(b"x").decode()
        )

        client.generate_text_to_image("a cat")

        assert "style" not in mock_oc.images.generate.call_args.kwargs

    def test_result_images_decoded(self, mock_openai_client):
        client, mock_oc = mock_openai_client
        img_bytes = _fake_image_bytes()
        b64 = base64.b64encode(img_bytes).decode()
        mock_oc.images.generate.return_value = _mock_images_response(b64)

        result = client.generate_text_to_image("test")

        assert len(result.images) == 1
        assert result.images[0]["bytes"] == img_bytes
        assert result.images[0]["mime_type"] == "image/png"

    def test_multiple_results(self, mock_openai_client):
        client, mock_oc = mock_openai_client
        b64 = base64.b64encode(b"img").decode()
        mock_oc.images.generate.return_value = _mock_images_response(b64, n=3)

        result = client.generate_text_to_image("test", result_count=3)

        assert len(result.images) == 3

    def test_elapsed_ms_is_recorded_after_call(self, mock_openai_client):
        client, mock_oc = mock_openai_client

        def slow_response(**_kwargs):
            time.sleep(0.005)
            return _mock_images_response(base64.b64encode(b"img").decode())

        mock_oc.images.generate.side_effect = slow_response

        result = client.generate_text_to_image("test")

        assert result.elapsed_ms > 0


# ─── generate_image_to_image ────────────────────────────────────────────────────

class TestImageToImage:
    def test_opens_file_and_calls_edit(self, mock_openai_client):
        client, mock_oc = mock_openai_client
        mock_oc.images.edit.return_value = _mock_images_response(
            base64.b64encode(b"result").decode()
        )

        with patch("builtins.open", MagicMock(return_value=io.BytesIO(b"fake-img"))):
            result = client.generate_image_to_image(
                prompt="make it blue",
                input_image_path="/path/to/ref.png",
            )

        mock_oc.images.edit.assert_called_once()
        call_kwargs = mock_oc.images.edit.call_args.kwargs
        assert call_kwargs["prompt"] == "make it blue"
        assert call_kwargs["model"] == "gpt-image-2"
        assert "quality" not in call_kwargs
        assert call_kwargs["extra_body"] == {"quality": "high"}
        assert result.images[0]["mime_type"] == "image/png"

    def test_accepts_pathlib_path(self, mock_openai_client):
        client, mock_oc = mock_openai_client
        mock_oc.images.edit.return_value = _mock_images_response(
            base64.b64encode(b"x").decode()
        )
        from pathlib import Path

        with patch("builtins.open", MagicMock(return_value=io.BytesIO(b"fake"))):
            client.generate_image_to_image(prompt="x", input_image_path=Path("/a/b.png"))

        mock_oc.images.edit.assert_called_once()

    def test_accepts_multiple_reference_images(self, mock_openai_client):
        client, mock_oc = mock_openai_client
        mock_oc.images.edit.return_value = _mock_images_response(
            base64.b64encode(b"result").decode()
        )

        with patch("builtins.open") as mock_open:
            mock_open.side_effect = [
                io.BytesIO(b"person"),
                io.BytesIO(b"clothes"),
                io.BytesIO(b"background"),
            ]
            client.generate_image_to_image(
                prompt="combine references",
                input_image_paths=["person.png", "clothes.png", "background.jpg"],
            )

        call_kwargs = mock_oc.images.edit.call_args.kwargs
        assert isinstance(call_kwargs["image"], list)
        assert len(call_kwargs["image"]) == 3


# ─── edit_image_with_mask ───────────────────────────────────────────────────────

class TestEditImageWithMask:
    def test_both_image_and_mask_passed(self, mock_openai_client):
        client, mock_oc = mock_openai_client
        mock_oc.images.edit.return_value = _mock_images_response(
            base64.b64encode(b"edited").decode()
        )

        with patch("builtins.open") as mock_open:
            mock_open.side_effect = [
                io.BytesIO(b"original"),
                io.BytesIO(b"mask"),
            ]
            result = client.edit_image_with_mask(
                prompt="remove background",
                input_image_path="/original.png",
                mask_image_path="/mask.png",
            )

        call_kwargs = mock_oc.images.edit.call_args.kwargs
        assert call_kwargs["prompt"] == "remove background"
        assert "image" in call_kwargs
        assert "mask" in call_kwargs
        assert "quality" not in call_kwargs
        assert call_kwargs["extra_body"] == {"quality": "high"}


# ─── Error handling ─────────────────────────────────────────────────────────────

class TestErrorHandling:
    def test_rate_limit_raises_app_exception(self, mock_openai_client):
        client, mock_oc = mock_openai_client
        from openai._exceptions import RateLimitError

        mock_oc.images.generate.side_effect = RateLimitError(
            message="Rate limit",
            response=MagicMock(headers={"retry-after": "30"}),
            body=None,
        )

        with pytest.raises(Exception) as exc_info:
            client.generate_text_to_image("test")
        # Should be wrapped in AppException by _handle_api_error
        assert exc_info.value.code == "OPENAI_RATE_LIMITED"

    def test_openai_api_error_raises_app_exception(self, mock_openai_client):
        client, mock_oc = mock_openai_client
        from openai._exceptions import APIError

        mock_oc.images.generate.side_effect = APIError(
            message="Server error",
            request=MagicMock(),
            body=None,
        )

        with pytest.raises(Exception) as exc_info:
            client.generate_text_to_image("test")
        assert exc_info.value.code == "OPENAI_API_ERROR"

    def test_openai_timeout_raises_timeout_code(self, mock_openai_client):
        client, mock_oc = mock_openai_client
        from openai import APITimeoutError

        mock_oc.images.generate.side_effect = APITimeoutError(
            request=httpx.Request("POST", "https://api.example.test/v1/images/generations"),
        )

        with pytest.raises(Exception) as exc_info:
            client.generate_text_to_image("test")

        assert exc_info.value.code == "OPENAI_TIMEOUT"

    def test_unknown_exception_raises_internal_error(self, mock_openai_client):
        client, mock_oc = mock_openai_client
        mock_oc.images.generate.side_effect = RuntimeError("boom")

        with pytest.raises(Exception) as exc_info:
            client.generate_text_to_image("test")
        assert exc_info.value.code == "OPENAI_UNEXPECTED_ERROR"

    def test_api_key_not_in_logs(self, mock_openai_client, caplog):
        client, mock_oc = mock_openai_client
        from openai._exceptions import APIError

        mock_oc.images.generate.side_effect = APIError(
            message="Auth failed",
            request=MagicMock(),
            body=None,
        )

        with pytest.raises(Exception):
            client.generate_text_to_image("test")

        for record in caplog.records:
            assert "sk-test-key" not in record.getMessage()
            assert "sk-test" not in record.getMessage()


# ─── MIME type mapping ──────────────────────────────────────────────────────────

class TestMimeTypeMapping:
    @pytest.mark.parametrize("fmt,expected", [
        ("png", "image/png"),
        ("jpeg", "image/jpeg"),
        ("jpg", "image/jpeg"),
        ("webp", "image/webp"),
    ])
    def test_known_formats(self, fmt, expected):
        assert IMAGE_MIME_TYPE[fmt] == expected

    def test_unknown_format_defaults_to_png(self):
        assert IMAGE_MIME_TYPE.get("gif", "image/png") == "image/png"


# ─── get_openai_client singleton ────────────────────────────────────────────────

class TestGetClient:
    def test_returns_openai_image_client(self, mock_settings):
        import app.modules.ai.openai_client as mod

        runtime = MagicMock(
            enabled=True,
            api_key="sk-runtime",
            base_url="https://runtime.example/v1",
            model="gpt-image-2",
            timeout_seconds=120,
        )
        with patch("app.modules.ai.openai_client.load_image_model_runtime_config", return_value=runtime), \
             patch("app.modules.ai.openai_client.OpenAI"):
            mod._client = None
            client = get_openai_client()
            assert isinstance(client, OpenAIImageClient)

    def test_caches_client(self, mock_settings):
        import app.modules.ai.openai_client as mod

        runtime = MagicMock(
            enabled=True,
            api_key="sk-runtime",
            base_url="https://runtime.example/v1",
            model="gpt-image-2",
            timeout_seconds=120,
        )
        with patch("app.modules.ai.openai_client.load_image_model_runtime_config", return_value=runtime), \
             patch("app.modules.ai.openai_client.OpenAI"):
            mod._client = None
            c1 = get_openai_client()
            c2 = get_openai_client()
            assert c1 is c2


def _backup_runtime_config(**overrides):
    from app.modules.admin.configs.secure_schemas import ImageModelInternalConfig

    data = {
        "enabled": True,
        "provider": "openai_compatible",
        "base_url": "https://primary.example/v1",
        "api_key": "sk-primary",
        "model": "gpt-image-2",
        "timeout_seconds": 180,
        "backup_image_model_enabled": True,
        "backup_image_model_base_url": "https://grsaiapi.com",
        "backup_image_model_api_key": "backup-secret",
        "backup_image_model_name": "gpt-image-2",
        "backup_image_model_reply_type": "json",
    }
    data.update(overrides)
    return ImageModelInternalConfig(**data)


class TestGrsaiImageBackupClient:
    def test_success_posts_normalized_endpoint_and_downloads_result(self):
        from app.modules.ai.grsai_client import GrsaiImageBackupClient

        fake_http = MagicMock()
        fake_http.post.return_value = httpx.Response(
            200,
            json={
                "id": "backup-task-1",
                "status": "succeeded",
                "results": [{"url": "https://files.example/result.png"}],
            },
            request=httpx.Request("POST", "https://grsaiapi.com/v1/api/generate"),
        )
        fake_http.get.return_value = httpx.Response(
            200,
            content=b"image-bytes",
            headers={"content-type": "image/png"},
            request=httpx.Request("GET", "https://files.example/result.png"),
        )

        with patch("app.modules.ai.grsai_client.httpx.Client") as mock_client_cls:
            mock_client_cls.return_value.__enter__.return_value = fake_http
            client = GrsaiImageBackupClient(
                _backup_runtime_config(
                    backup_image_model_base_url="https://grsaiapi.com/v1/api/generate"
                )
            )
            result = client.generate(prompt="a cat", aspect_ratio="1024x1024", result_count=1)

        assert result.provider == "backup_grsai_gpt_image_2"
        assert result.request_id == "backup-task-1"
        assert result.images == [{"bytes": b"image-bytes", "mime_type": "image/png"}]
        post_args = fake_http.post.call_args
        assert post_args.args[0] == "https://grsaiapi.com/v1/api/generate"
        assert post_args.kwargs["json"] == {
            "model": "gpt-image-2",
            "prompt": "a cat",
            "images": [],
            "aspectRatio": "1024x1024",
            "replyType": "json",
        }
        assert post_args.kwargs["headers"]["Authorization"] == "Bearer backup-secret"

    def test_violation_maps_to_content_error(self):
        from app.modules.ai.grsai_client import GrsaiImageBackupClient

        fake_http = MagicMock()
        fake_http.post.return_value = httpx.Response(
            200,
            json={"id": "task", "status": "violation", "error": "content violation"},
            request=httpx.Request("POST", "https://grsaiapi.com/v1/api/generate"),
        )

        with patch("app.modules.ai.grsai_client.httpx.Client") as mock_client_cls:
            mock_client_cls.return_value.__enter__.return_value = fake_http
            client = GrsaiImageBackupClient(_backup_runtime_config())
            with pytest.raises(Exception) as exc_info:
                client.generate(prompt="bad prompt")

        assert exc_info.value.code == "BACKUP_IMAGE_MODEL_CONTENT_VIOLATION"

    @pytest.mark.parametrize(
        "payload,expected_code",
        [
            ({"id": "task", "status": "succeeded", "results": []}, "BACKUP_IMAGE_MODEL_EMPTY_RESULTS"),
            ({"id": "task", "status": "running"}, "BACKUP_IMAGE_MODEL_API_ERROR"),
            ({"id": "task", "status": "failed", "error": "generate failed"}, "BACKUP_IMAGE_MODEL_API_ERROR"),
        ],
    )
    def test_unsuccessful_business_status_raises(self, payload, expected_code):
        from app.modules.ai.grsai_client import GrsaiImageBackupClient

        fake_http = MagicMock()
        fake_http.post.return_value = httpx.Response(
            200,
            json=payload,
            request=httpx.Request("POST", "https://grsaiapi.com/v1/api/generate"),
        )

        with patch("app.modules.ai.grsai_client.httpx.Client") as mock_client_cls:
            mock_client_cls.return_value.__enter__.return_value = fake_http
            client = GrsaiImageBackupClient(_backup_runtime_config())
            with pytest.raises(Exception) as exc_info:
                client.generate(prompt="a cat")

        assert exc_info.value.code == expected_code


class TestShouldFailover:
    def test_retryable_errors_trigger_failover(self):
        from app.core.exceptions import AppException
        from app.modules.ai.grsai_client import should_failover

        assert should_failover(AppException("OPENAI_TIMEOUT", "timeout", 504)) is True
        assert should_failover(Exception("excessive system load")) is True
        assert should_failover(Exception("server overloaded 503")) is True

    def test_non_retryable_errors_do_not_trigger_failover(self):
        from app.core.exceptions import AppException
        from app.modules.ai.grsai_client import should_failover

        assert should_failover(AppException("OPENAI_INVALID_REQUEST", "invalid request", 400)) is False
        assert should_failover(Exception("invalid api key")) is False
        assert should_failover(Exception("内容违规")) is False
