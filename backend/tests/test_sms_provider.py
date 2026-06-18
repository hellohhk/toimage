from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.modules.auth.sms import (
    AliyunSmsProvider,
    _code_template_param,
    _normalize_phone_for_aliyun,
)


def test_normalize_china_phone_for_aliyun():
    assert _normalize_phone_for_aliyun("+8613800138000") == "13800138000"
    assert _normalize_phone_for_aliyun("+12125550123") == "+12125550123"


def test_code_template_param():
    assert _code_template_param("123456") == '{"code":"123456"}'


@pytest.mark.asyncio
async def test_aliyun_provider_requires_settings(monkeypatch):
    monkeypatch.setenv("SMS_PROVIDER", "aliyun")
    monkeypatch.delenv("ALIYUN_SMS_ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("ALIYUN_SMS_ACCESS_KEY_SECRET", raising=False)
    monkeypatch.delenv("ALIYUN_SMS_SIGN_NAME", raising=False)
    monkeypatch.delenv("ALIYUN_SMS_TEMPLATE_CODE", raising=False)
    get_settings.cache_clear()

    with pytest.raises(AppException) as exc_info:
        await AliyunSmsProvider().send_code("+8613800138000", "123456", "login")

    assert exc_info.value.code == "SMS_PROVIDER_NOT_CONFIGURED"


@pytest.mark.asyncio
async def test_aliyun_provider_sends_code(monkeypatch):
    monkeypatch.setenv("SMS_PROVIDER", "aliyun")
    monkeypatch.setenv("ALIYUN_SMS_ACCESS_KEY_ID", "test-key-id")
    monkeypatch.setenv("ALIYUN_SMS_ACCESS_KEY_SECRET", "test-key-secret")
    monkeypatch.setenv("ALIYUN_SMS_SIGN_NAME", "测试签名")
    monkeypatch.setenv("ALIYUN_SMS_TEMPLATE_CODE", "SMS_123456789")
    monkeypatch.setenv("ALIYUN_SMS_REGION_ID", "cn-hangzhou")
    monkeypatch.setenv("ALIYUN_SMS_ENDPOINT", "dysmsapi.aliyuncs.com")
    get_settings.cache_clear()

    provider = AliyunSmsProvider()
    mock_client = MagicMock()
    mock_client.send_sms_with_options_async = AsyncMock(
        return_value=SimpleNamespace(
            body=SimpleNamespace(code="OK", request_id="request-1", biz_id="biz-1"),
        ),
    )

    with patch.object(provider, "_create_client", return_value=mock_client):
        await provider.send_code("+8613800138000", "654321", "login")

    request = mock_client.send_sms_with_options_async.await_args.args[0]
    assert request.phone_numbers == "13800138000"
    assert request.sign_name == "测试签名"
    assert request.template_code == "SMS_123456789"
    assert request.template_param == '{"code":"654321"}'


@pytest.mark.asyncio
async def test_aliyun_provider_rejects_non_ok_response(monkeypatch):
    monkeypatch.setenv("SMS_PROVIDER", "aliyun")
    monkeypatch.setenv("ALIYUN_SMS_ACCESS_KEY_ID", "test-key-id")
    monkeypatch.setenv("ALIYUN_SMS_ACCESS_KEY_SECRET", "test-key-secret")
    monkeypatch.setenv("ALIYUN_SMS_SIGN_NAME", "测试签名")
    monkeypatch.setenv("ALIYUN_SMS_TEMPLATE_CODE", "SMS_123456789")
    get_settings.cache_clear()

    provider = AliyunSmsProvider()
    mock_client = MagicMock()
    mock_client.send_sms_with_options_async = AsyncMock(
        return_value=SimpleNamespace(
            body=SimpleNamespace(code="isv.BUSINESS_LIMIT_CONTROL", request_id="request-2"),
        ),
    )

    with patch.object(provider, "_create_client", return_value=mock_client):
        with pytest.raises(AppException) as exc_info:
            await provider.send_code("+8613800138000", "654321", "login")

    assert exc_info.value.code == "SMS_SEND_FAILED"