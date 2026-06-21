"""FastAPI router for billing products and IAP verification."""

import uuid
from urllib.parse import parse_qsl

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.auth.dependencies import get_current_user_id
from app.modules.billing.schemas import (
    BillingOrderStatusResponse,
    CreditTransactionResponse,
    CreditProductResponse,
    IapVerifyRequest,
    IapVerifyResponse,
    SubscriptionProductResponse,
    ZpayCreateOrderRequest,
    ZpayCreateOrderResponse,
)
from app.modules.billing.iap_service import IapService
from app.modules.billing.zpay_service import ZPAY_SUCCESS_TEXT, ZpayService
from app.repositories.billing import BillingRepository


router = APIRouter(prefix="/v1/billing", tags=["billing"])


# ─── GET /v1/billing/products ────────────────────────────────────────────────

@router.get("/products")
async def list_products(
    platform: str | None = Query(default=None),
    product_type: str | None = Query(default=None, alias="type"),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Return active products grouped by type.

    Requires no authentication — product catalogue is public.
    By default only enabled payment platforms are exposed.
    """
    settings = get_settings()
    normalized_type = {"credit": "credit_pack", "subscription": "subscription"}.get(product_type or "")
    if product_type is not None and normalized_type is None:
        return success({"credit_products": [], "subscription_products": []})

    enabled_platforms = set(settings.enabled_payment_platforms_list)
    requested_platform = platform.strip() if platform else None

    if requested_platform is not None and requested_platform not in enabled_platforms:
        return success({"credit_products": [], "subscription_products": []})

    active_platforms = [requested_platform] if requested_platform else list(enabled_platforms)

    repo = BillingRepository(session)
    products = []
    for active_platform in active_platforms:
        products.extend(await repo.list_products(active_platform))

    credit_products = []
    subscription_products = []

    for p in products:
        if normalized_type is not None and p.product_type != normalized_type:
            continue
        if p.product_type == "credit_pack":
            credit_products.append(CreditProductResponse(
                product_id=p.product_id,
                name=p.name,
                credits=p.credits,
                price_cents=p.price_cents,
                currency=p.currency,
            ))
        elif p.product_type == "subscription":
            subscription_products.append(SubscriptionProductResponse(
                product_id=p.product_id,
                name=p.name,
                monthly_quota=p.monthly_quota,
                price_cents=p.price_cents,
                currency=p.currency,
            ))

    return success({
        "credit_products": [c.model_dump() for c in credit_products],
        "subscription_products": [s.model_dump() for s in subscription_products],
    })


@router.get("/credit-transactions")
async def list_credit_transactions(
    tx_type: str | None = Query(default=None, alias="type"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> dict:
    repo = BillingRepository(session)
    transactions = await repo.get_transaction_history(
        user_id,
        tx_type=tx_type,
        offset=offset,
        limit=limit,
    )
    items = [
        CreditTransactionResponse(
            id=str(tx.id),
            type=tx.type,
            amount=tx.amount,
            delta=tx.amount,
            balance_after=tx.balance_after,
            description=tx.description,
            related_job_id=str(tx.related_job_id) if tx.related_job_id else None,
            related_payment_id=str(tx.related_payment_id) if tx.related_payment_id else None,
            related_redeem_code_id=str(tx.related_redeem_code_id) if tx.related_redeem_code_id else None,
            feature_key=tx.feature_key,
            credit_cost=tx.credit_cost,
            created_at=tx.created_at,
        ).model_dump()
        for tx in transactions
    ]
    return success({
        "items": items,
        "transactions": items,
        "offset": offset,
        "limit": limit,
    })


# ─── POST /v1/billing/ios/verify ──────────────────────────────────────────────

@router.post("/ios/verify", response_model=IapVerifyResponse)
async def verify_ios_purchase(
    request: IapVerifyRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
    mock: bool = Query(
        default=False,
        description="[DEV only] Set true to skip idempotency checks for local testing.",
    ),
) -> IapVerifyResponse:
    """Verify an App Store purchase and grant entitlements.

    **Development mode** (`APP_ENV=development`):
      - Looks up the product in the database.
      - Grants credits or activates a subscription.
      - Records a payment and transaction.
      - Set `mock=true` to bypass idempotency checks (for rapid local testing).

    **Production mode** (`APP_ENV=production`):
      - TODO: integrate App Store Server API (receipt validation).
      - Never grants entitlements without server-side verification.
      - Validates `purchase_token` against Apple servers.

    Idempotency: duplicate `transaction_id` values are safe —
    the first verified purchase is granted; subsequent requests
    return `success=true` with the original grant details.
    """
    svc = IapService(session)
    return await svc.verify_and_grant(request, user_id, mock=mock)


# ─── POST /v1/billing/android/verify ───────────────────────────────────────

@router.post("/android/verify", response_model=IapVerifyResponse)
async def verify_android_purchase(
    request: IapVerifyRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
    mock: bool = Query(
        default=False,
        description="[DEV only] Set true to skip idempotency checks for local testing.",
    ),
) -> IapVerifyResponse:
    """Verify a Google Play purchase and grant entitlements.

    **Development mode** (`APP_ENV=development`):
      - Looks up the product in the database.
      - Grants credits or activates a subscription.
      - Records a payment and transaction.
      - Set `mock=true` to bypass idempotency checks (for rapid local testing).

    **Production mode** (`APP_ENV=production`):
      - TODO: integrate Google Play Developer API (purchase acknowledgement).
      - Validates `purchase_token` against Google Play servers.
      - Checks `purchaseState == PURCHASED` before granting.

    Idempotency: duplicate `transaction_id` / `purchase_token` values are safe —
    the first verified purchase is granted; subsequent requests
    return `success=true` with the original grant details.
    """
    svc = IapService(session)
    return await svc.verify_and_grant(request, user_id, mock=mock)


@router.post("/zpay/create-order")
async def create_zpay_order(
    request: ZpayCreateOrderRequest,
    http_request: Request,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await ZpayService(session).create_order(
        user_id=user_id,
        product_id=request.product_id,
        pay_type=request.pay_type,
        payment_mode=request.payment_mode,
        client_ip=_client_ip(http_request),
    )
    return success(ZpayCreateOrderResponse(
        order_id=str(result.order_id),
        out_trade_no=result.out_trade_no,
        pay_url=result.pay_url,
        payment_mode=result.payment_mode,
        qr_code_url=result.qr_code_url,
    ).model_dump())


def _client_ip(request: Request) -> str:
    forwarded_for = request.headers.get("x-forwarded-for", "")
    if forwarded_for:
        return forwarded_for.split(",", 1)[0].strip()
    real_ip = request.headers.get("x-real-ip", "").strip()
    if real_ip:
        return real_ip
    return request.client.host if request.client else "127.0.0.1"


@router.get("/orders/{order_id}")
async def get_order_status(
    order_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await ZpayService(session).get_user_order_status(user_id=user_id, order_id=order_id)
    return success(BillingOrderStatusResponse(
        order_id=str(result.order_id),
        out_trade_no=result.out_trade_no,
        provider=result.provider,
        product_id=result.product_id,
        status=result.status,
        amount_cents=result.amount_cents,
        currency=result.currency,
        paid_at=result.paid_at.isoformat() if result.paid_at else None,
        created_at=result.created_at.isoformat(),
    ).model_dump())


async def _notify_payload(request: Request) -> dict[str, object | None]:
    if request.method == "GET":
        return dict(request.query_params)
    body = (await request.body()).decode("utf-8")
    return dict(parse_qsl(body, keep_blank_values=True))


@router.api_route("/zpay/notify", methods=["GET", "POST"], response_class=PlainTextResponse)
async def zpay_notify(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> PlainTextResponse:
    payload = await _notify_payload(request)
    result = await ZpayService(session).handle_notify(payload)
    return PlainTextResponse(result)


@router.get("/zpay/return", response_class=PlainTextResponse)
async def zpay_return() -> PlainTextResponse:
    return PlainTextResponse(ZPAY_SUCCESS_TEXT)
