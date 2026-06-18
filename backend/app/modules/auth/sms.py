from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod
from typing import Any

from fastapi import status

from app.core.config import Settings, get_settings
from app.core.exceptions import AppException, INTERNAL_SERVER_ERROR

logger = logging.getLogger(__name__)

SMS_PROVIDER_NOT_CONFIGURED = "SMS_PROVIDER_NOT_CONFIGURED"
SMS_SEND_FAILED = "SMS_SEND_FAILED"


class SmsProvider(ABC):
    @abstractmethod
    async def send_code(self, phone: str, code: str, purpose: str) -> None:
        raise NotImplementedError


class MockSmsProvider(SmsProvider):
    async def send_code(self, phone: str, code: str, purpose: str) -> None:
        logger.info(
            "Mock SMS verification code",
            extra={"phone": phone, "purpose": purpose, "code": code},
        )


def _mask_phone(phone: str) -> str:
    normalized = phone.strip()
    if len(normalized) <= 4:
        return "****"
    return f"{normalized[:3]}****{normalized[-4:]}"


def _normalize_phone_for_aliyun(phone: str) -> str:
    normalized = phone.strip()
    if normalized.startswith("+86") and len(normalized) == 14 and normalized[3:].isdigit():
        return normalized[3:]
    return normalized


def _code_template_param(code: str) -> str:
    return json.dumps({"code": code}, ensure_ascii=False, separators=(",", ":"))


class AliyunSmsProvider(SmsProvider):
    def _validate_settings(self, settings: Settings) -> None:
        missing = [
            name
            for name, value in {
                "ALIYUN_SMS_ACCESS_KEY_ID": settings.aliyun_sms_access_key_id,
                "ALIYUN_SMS_ACCESS_KEY_SECRET": settings.aliyun_sms_access_key_secret,
                "ALIYUN_SMS_SIGN_NAME": settings.aliyun_sms_sign_name,
                "ALIYUN_SMS_TEMPLATE_CODE": settings.aliyun_sms_template_code,
            }.items()
            if not value
        ]
        if missing:
            raise AppException(
                SMS_PROVIDER_NOT_CONFIGURED,
                f"Aliyun SMS provider missing required settings: {', '.join(missing)}",
                status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def _create_client(self, settings: Settings):
        from alibabacloud_credentials.client import Client as CredentialClient
        from alibabacloud_credentials import models as credential_models
        from alibabacloud_dysmsapi20170525.client import Client as DysmsapiClient
        from alibabacloud_tea_openapi import models as open_api_models

        credential = CredentialClient(
            credential_models.Config(
                type="access_key",
                access_key_id=settings.aliyun_sms_access_key_id,
                access_key_secret=settings.aliyun_sms_access_key_secret,
            ),
        )
        config = open_api_models.Config(
            credential=credential,
            endpoint=settings.aliyun_sms_endpoint,
            region_id=settings.aliyun_sms_region_id,
        )
        return DysmsapiClient(config)

    def _create_request(self, settings: Settings, phone: str, code: str):
        from alibabacloud_dysmsapi20170525 import models as dysmsapi_models

        return dysmsapi_models.SendSmsRequest(
            phone_numbers=_normalize_phone_for_aliyun(phone),
            sign_name=settings.aliyun_sms_sign_name,
            template_code=settings.aliyun_sms_template_code,
            template_param=_code_template_param(code),
        )

    def _runtime_options(self):
        from alibabacloud_tea_util import models as util_models

        return util_models.RuntimeOptions()

    async def send_code(self, phone: str, code: str, purpose: str) -> None:
        settings = get_settings()
        self._validate_settings(settings)
        masked_phone = _mask_phone(phone)
        try:
            client = self._create_client(settings)
            request = self._create_request(settings, phone, code)
            response = await client.send_sms_with_options_async(
                request,
                self._runtime_options(),
            )
            body = getattr(response, "body", None)
            result_code = getattr(body, "code", None)
            if result_code != "OK":
                logger.warning(
                    "Aliyun SMS provider rejected request",
                    extra={
                        "phone": masked_phone,
                        "purpose": purpose,
                        "aliyun_code": result_code,
                        "request_id": getattr(body, "request_id", None),
                    },
                )
                raise AppException(
                    SMS_SEND_FAILED,
                    "短信发送失败，请稍后重试",
                    status.HTTP_502_BAD_GATEWAY,
                )

            logger.info(
                "Aliyun SMS verification code sent",
                extra={
                    "phone": masked_phone,
                    "purpose": purpose,
                    "request_id": getattr(body, "request_id", None),
                    "biz_id": getattr(body, "biz_id", None),
                },
            )
        except AppException:
            raise
        except Exception as exc:
            error_data: dict[str, Any] = getattr(exc, "data", {}) or {}
            logger.warning(
                "Aliyun SMS provider request failed",
                extra={
                    "phone": masked_phone,
                    "purpose": purpose,
                    "recommend": error_data.get("Recommend"),
                    "error_type": type(exc).__name__,
                },
            )
            raise AppException(
                SMS_SEND_FAILED,
                "短信发送失败，请稍后重试",
                status.HTTP_502_BAD_GATEWAY,
            ) from exc


def get_sms_provider() -> SmsProvider:
    settings = get_settings()
    provider = settings.sms_provider.strip().lower()
    if provider == "mock":
        return MockSmsProvider()
    if provider == "aliyun":
        return AliyunSmsProvider()
    raise AppException(
        INTERNAL_SERVER_ERROR,
        f"Unsupported SMS_PROVIDER: {settings.sms_provider}",
        status.HTTP_500_INTERNAL_SERVER_ERROR,
    )