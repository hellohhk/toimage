"""Zpay payment order creation, signing, and notify processing."""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Mapping
from urllib.parse import urlencode

import httpx
from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.modules.admin.configs.secure_service import AdminSecureConfigService
from app.modules.admin.configs.secure_schemas import ZpayInternalConfig
from app.modules.billing.models import Product
from app.modules.payments.models import Payment
from app.repositories.billing import BillingRepository

ZPAY_PLATFORM = "zpay"
ZPAY_SUCCESS_TEXT = "success"


@dataclass(slots=True)
class ZpayOrderResult:
    order_id: uuid.UUID
    out_trade_no: str
    pay_url: str
    payment_mode: str
    qr_code_url: str | None = None


@dataclass(slots=True)
class BillingOrderStatus:
    order_id: uuid.UUID
    out_trade_no: str | None
    provider: str
    product_id: str
    status: str
    amount_cents: int | None
    currency: str | None
    paid_at: datetime | None
    created_at: datetime


def sign_zpay_params(params: Mapping[str, object | None], merchant_key: str) -> str:
    """Return Zpay MD5 sign.

    Zpay signs non-empty values sorted by ASCII key order, excluding
    sign/sign_type. Values are not URL-encoded before signing.
    """
    items = []
    for key, value in params.items():
        if key in {"sign", "sign_type"} or value is None:
            continue
        text = str(value)
        if text == "":
            continue
        items.append((key, text))
    raw = "&".join(f"{key}={value}" for key, value in sorted(items, key=lambda item: item[0]))
    return hashlib.md5(f"{raw}{merchant_key}".encode("utf-8")).hexdigest()


def _yuan_to_cents(value: str) -> int:
    try:
        decimal_value = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError) as exc:
        raise AppException("ZPAY_AMOUNT_INVALID", "Invalid Zpay amount", status.HTTP_400_BAD_REQUEST) from exc
    return int(decimal_value * 100)


def _cents_to_yuan(cents: int) -> str:
    return str((Decimal(cents) / Decimal(100)).quantize(Decimal("0.01")))


def _join_url(base_url: str, path: str) -> str:
    base = base_url.rstrip("/")
    clean_path = path if path.startswith("/") else f"/{path}"
    return f"{base}{clean_path}"


class ZpayService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = BillingRepository(session)

    async def create_order(
        self,
        *,
        user_id: uuid.UUID,
        product_id: str,
        pay_type: str,
        payment_mode: str = "page",
        client_ip: str = "127.0.0.1",
    ) -> ZpayOrderResult:
        config = await self._load_enabled_config()
        if payment_mode not in {"page", "api"}:
            raise AppException("ZPAY_PAYMENT_MODE_INVALID", "Unsupported Zpay payment mode", status.HTTP_400_BAD_REQUEST)
        if pay_type not in config.supported_pay_types:
            raise AppException("ZPAY_PAY_TYPE_UNSUPPORTED", "Unsupported Zpay pay_type", status.HTTP_400_BAD_REQUEST)

        product = await self.repo.get_product(ZPAY_PLATFORM, product_id)
        if product is None:
            raise AppException("PRODUCT_NOT_FOUND", "Product not found for Zpay", status.HTTP_404_NOT_FOUND)
        if product.price_cents is None or product.price_cents <= 0:
            raise AppException("PRODUCT_PRICE_INVALID", "Product price is not configured", status.HTTP_400_BAD_REQUEST)

        out_trade_no = self._new_out_trade_no()
        cid = self._cid_for_pay_type(config, pay_type)
        raw_receipt = {
            "provider": ZPAY_PLATFORM,
            "status": "pending",
            "pay_type": pay_type,
            "payment_mode": payment_mode,
        }
        if cid:
            raw_receipt["cid"] = cid
        payment = await self.repo.create_payment(
            user_id=user_id,
            platform=ZPAY_PLATFORM,
            product_id=product.product_id,
            transaction_id=None,
            purchase_token=None,
            order_id=out_trade_no,
            amount_cents=product.price_cents,
            currency=product.currency or "CNY",
            raw_receipt=raw_receipt,
        )

        base_params = {
            "pid": config.pid,
            "type": pay_type,
            "out_trade_no": out_trade_no,
            "notify_url": config.notify_url,
            "return_url": config.return_url,
            "name": product.name,
            "money": _cents_to_yuan(product.price_cents),
        }
        if cid:
            base_params["cid"] = cid
        if payment_mode == "api":
            api_params = {
                **base_params,
                "clientip": client_ip or "127.0.0.1",
                "device": "pc",
                "sign_type": config.sign_type,
            }
            api_params["sign"] = sign_zpay_params(api_params, config.key)
            api_result = await self._create_api_payment(config, api_params)
            return ZpayOrderResult(
                order_id=payment.id,
                out_trade_no=out_trade_no,
                pay_url=api_result["pay_url"] or api_result["qr_code_url"],
                payment_mode=payment_mode,
                qr_code_url=api_result["qr_code_url"],
            )

        page_params = {
            **base_params,
            "sitename": config.site_name,
            "sign_type": config.sign_type,
        }
        page_params["sign"] = sign_zpay_params(page_params, config.key)
        pay_url = f"{_join_url(config.gateway_url, config.submit_path)}?{urlencode(page_params)}"
        return ZpayOrderResult(
            order_id=payment.id,
            out_trade_no=out_trade_no,
            pay_url=pay_url,
            payment_mode=payment_mode,
        )

    @staticmethod
    def _cid_for_pay_type(config: ZpayInternalConfig, pay_type: str) -> str:
        if pay_type == "alipay":
            return config.alipay_cid.strip() or config.cid.strip()
        if pay_type == "wxpay":
            return config.wxpay_cid.strip() or config.cid.strip()
        return config.cid.strip()

    async def get_user_order_status(self, *, user_id: uuid.UUID, order_id: uuid.UUID) -> BillingOrderStatus:
        payment = await self.repo.get_payment_by_id(order_id, user_id=user_id)
        if payment is None:
            raise AppException("PAYMENT_NOT_FOUND", "Order not found", status.HTTP_404_NOT_FOUND)
        return self._status_payload(payment)

    async def handle_notify(self, payload: Mapping[str, object | None]) -> str:
        config = await self._load_enabled_config()
        self._verify_notify_payload(payload, config)

        out_trade_no = str(payload.get("out_trade_no") or "")
        payment = await self.repo.get_payment_by_order_id(
            out_trade_no,
            platform=ZPAY_PLATFORM,
            for_update=True,
        )
        if payment is None:
            raise AppException("ZPAY_ORDER_NOT_FOUND", "Zpay order not found", status.HTTP_404_NOT_FOUND)
        if payment.platform != ZPAY_PLATFORM:
            raise AppException("ZPAY_PROVIDER_MISMATCH", "Payment provider mismatch", status.HTTP_400_BAD_REQUEST)

        paid_cents = _yuan_to_cents(str(payload.get("money") or ""))
        if payment.amount_cents != paid_cents:
            raise AppException("ZPAY_AMOUNT_MISMATCH", "Zpay paid amount does not match order", status.HTTP_400_BAD_REQUEST)

        raw_receipt = dict(payment.raw_receipt or {})
        raw_receipt["notify"] = {key: None if value is None else str(value) for key, value in payload.items()}
        raw_receipt["provider"] = ZPAY_PLATFORM
        payment.raw_receipt = raw_receipt

        if payment.verified:
            await self.session.flush()
            return ZPAY_SUCCESS_TEXT

        product = await self.repo.get_product(ZPAY_PLATFORM, payment.product_id)
        if product is None:
            raise AppException("PRODUCT_NOT_FOUND", "Product not found for Zpay order", status.HTTP_404_NOT_FOUND)

        trade_no = str(payload.get("trade_no") or "")
        payment.transaction_id = trade_no or payment.transaction_id

        if product.product_type == "credit_pack":
            await self.repo.grant_credits(
                user_id=payment.user_id,
                amount=product.credits,
                payment_id=payment.id,
                description=f"Zpay purchase: {product.name}",
            )
            await self.repo.mark_payment_verified(
                payment_id=payment.id,
                credits_granted=product.credits,
                subscription_granted=False,
            )
        elif product.product_type == "subscription":
            await self._grant_subscription(payment, product)
            await self.repo.mark_payment_verified(
                payment_id=payment.id,
                credits_granted=0,
                subscription_granted=True,
            )
        else:
            raise AppException("UNKNOWN_PRODUCT_TYPE", f"Unknown product type: {product.product_type}", status.HTTP_400_BAD_REQUEST)

        return ZPAY_SUCCESS_TEXT

    async def _grant_subscription(self, payment: Payment, product: Product) -> None:
        existing = await self.repo.list_user_subscriptions(payment.user_id)
        for subscription in existing:
            if subscription.status in ("active", "grace_period") and subscription.platform == ZPAY_PLATFORM:
                await self.repo.expire_subscription(subscription.id)

        now = datetime.now(timezone.utc)
        transaction_id = payment.transaction_id or payment.order_id
        await self.repo.create_subscription(
            user_id=payment.user_id,
            platform=ZPAY_PLATFORM,
            product_id=product.product_id,
            monthly_quota=product.monthly_quota,
            current_period_start=now,
            current_period_end=now + timedelta(days=30),
            original_transaction_id=transaction_id,
            latest_transaction_id=transaction_id,
        )

    async def _create_api_payment(
        self,
        config: ZpayInternalConfig,
        params: Mapping[str, object | None],
    ) -> dict[str, str]:
        url = _join_url(config.gateway_url, config.mapi_path)
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.post(url, data=params)
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise AppException("ZPAY_API_REQUEST_FAILED", "Failed to create Zpay API payment", status.HTTP_502_BAD_GATEWAY) from exc

        return self._parse_api_result(config, response)

    def _parse_api_result(
        self,
        config: ZpayInternalConfig,
        response: httpx.Response,
    ) -> dict[str, str]:
        payload = self._parse_api_response(response)
        code = str(payload.get("code") or payload.get("status") or "").strip()
        if code and code not in {"1", "200", "success", "SUCCESS"}:
            message = str(payload.get("msg") or payload.get("message") or "Zpay API payment creation failed")
            raise AppException("ZPAY_API_CREATE_FAILED", message, status.HTTP_502_BAD_GATEWAY)

        qr_code_url = self._first_text(
            payload,
            "img",
            "image",
            "qr_code_url",
            "qr_img",
            "qrcode_img",
        )
        qr_code_content = self._first_text(
            payload,
            "qrcode",
            "qr_code",
            "code_url",
        )
        pay_url = self._first_text(payload, "payurl", "pay_url", "url", "payurl2")
        if not qr_code_url and qr_code_content:
            qr_code_url = f"{_join_url(config.gateway_url, '/qrcode.php')}?{urlencode({'data': qr_code_content})}"
        if not qr_code_url and not qr_code_content and not pay_url:
            raise AppException("ZPAY_API_QR_MISSING", "Zpay API response did not include a QR code URL", status.HTTP_502_BAD_GATEWAY)
        return {
            "qr_code_url": qr_code_url or qr_code_content or pay_url,
            "pay_url": pay_url or qr_code_url or qr_code_content,
        }

    @staticmethod
    def _parse_api_response(response: httpx.Response) -> Mapping[str, Any]:
        try:
            data = response.json()
        except ValueError as exc:
            raise AppException("ZPAY_API_RESPONSE_INVALID", "Invalid Zpay API response", status.HTTP_502_BAD_GATEWAY) from exc
        if not isinstance(data, Mapping):
            raise AppException("ZPAY_API_RESPONSE_INVALID", "Invalid Zpay API response", status.HTTP_502_BAD_GATEWAY)
        return data

    @staticmethod
    def _first_text(payload: Mapping[str, Any], *keys: str) -> str:
        for key in keys:
            value = payload.get(key)
            if value is None:
                continue
            text = str(value).strip()
            if text:
                return text
        return ""

    def _verify_notify_payload(self, payload: Mapping[str, object | None], config: ZpayInternalConfig) -> None:
        expected_sign = sign_zpay_params(payload, config.key)
        received_sign = str(payload.get("sign") or "").lower()
        if not received_sign or received_sign != expected_sign:
            raise AppException("ZPAY_SIGN_INVALID", "Invalid Zpay signature", status.HTTP_400_BAD_REQUEST)
        sign_type = str(payload.get("sign_type") or config.sign_type).upper()
        if sign_type != config.sign_type.upper():
            raise AppException("ZPAY_SIGN_TYPE_MISMATCH", "Zpay sign_type mismatch", status.HTTP_400_BAD_REQUEST)
        if str(payload.get("pid") or "") != config.pid:
            raise AppException("ZPAY_PID_MISMATCH", "Zpay pid mismatch", status.HTTP_400_BAD_REQUEST)
        if str(payload.get("trade_status") or "") != "TRADE_SUCCESS":
            raise AppException("ZPAY_TRADE_NOT_SUCCESS", "Zpay trade is not successful", status.HTTP_400_BAD_REQUEST)
        if not str(payload.get("out_trade_no") or ""):
            raise AppException("ZPAY_OUT_TRADE_NO_MISSING", "Zpay out_trade_no missing", status.HTTP_400_BAD_REQUEST)

    async def _load_enabled_config(self) -> ZpayInternalConfig:
        config = await AdminSecureConfigService(self.session).get_zpay_internal()
        if not config.enabled:
            raise AppException("ZPAY_DISABLED", "Zpay is disabled", status.HTTP_400_BAD_REQUEST)
        if not config.gateway_url:
            raise AppException("ZPAY_GATEWAY_URL_MISSING", "Zpay gateway URL missing", status.HTTP_500_INTERNAL_SERVER_ERROR)
        if not config.pid:
            raise AppException("ZPAY_PID_MISSING", "Zpay pid missing", status.HTTP_500_INTERNAL_SERVER_ERROR)
        if not config.key:
            raise AppException("ZPAY_KEY_MISSING", "Zpay key missing", status.HTTP_500_INTERNAL_SERVER_ERROR)
        if config.sign_type.upper() != "MD5":
            raise AppException("ZPAY_SIGN_TYPE_UNSUPPORTED", "Only MD5 sign_type is supported", status.HTTP_500_INTERNAL_SERVER_ERROR)
        if not config.notify_url:
            raise AppException("ZPAY_NOTIFY_URL_MISSING", "Zpay notify URL missing", status.HTTP_500_INTERNAL_SERVER_ERROR)
        if not config.return_url:
            raise AppException("ZPAY_RETURN_URL_MISSING", "Zpay return URL missing", status.HTTP_500_INTERNAL_SERVER_ERROR)
        return config

    @staticmethod
    def _new_out_trade_no() -> str:
        return f"ZP{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}{uuid.uuid4().hex[:16]}"

    @staticmethod
    def _status_payload(payment: Payment) -> BillingOrderStatus:
        return BillingOrderStatus(
            order_id=payment.id,
            out_trade_no=payment.order_id,
            provider=payment.platform,
            product_id=payment.product_id,
            status="paid" if payment.verified else "pending",
            amount_cents=payment.amount_cents,
            currency=payment.currency,
            paid_at=payment.verified_at,
            created_at=payment.created_at,
        )
