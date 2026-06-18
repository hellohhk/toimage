"""In-App Purchase verification service.

Provides two environments:

* **Development** (`APP_ENV=development`)
  — Accepts any purchase payload, looks up the product in the DB,
  grants credits / activates subscriptions, and records a payment.
  Allows `mock=true` to bypass transaction_id uniqueness checks
  for rapid local testing.

* **Production** (`APP_ENV=production`)
  — TODO: integrate App Store Server API (iOS) and
  Google Play Developer API (Android) for real receipt / purchase
  verification.  Never grants entitlements in mock mode.

Idempotency: a purchase is only ever granted once.
Both `transaction_id` and `purchase_token` are checked before granting.

Logging: receipts and tokens are NEVER logged.
"""

from __future__ import annotations

import uuid
import logging
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.modules.billing.schemas import IapVerifyRequest, IapVerifyResponse, EntitlementsPayload
from app.repositories.billing import BillingRepository

log = logging.getLogger(__name__)

# ─── Platform constants ───────────────────────────────────────────────────────

PLATFORM_IOS = "ios"
PLATFORM_GOOGLE_PLAY = "android"


# ─── Grant result ─────────────────────────────────────────────────────────────

@dataclass
class GrantResult:
    granted: bool
    new_credit_balance: int = 0
    subscription_plan: str | None = None
    subscription_active: bool = False
    subscription_remaining: int = 0
    payment_id: uuid.UUID | None = None
    error_code: str | None = None
    error_message: str | None = None


# ─── IAP Service ─────────────────────────────────────────────────────────────

class IapService:
    """Orchestrates purchase verification and entitlement granting."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo = BillingRepository(session)
        self._settings = get_settings()
        self._is_dev = self._settings.app_env == "development"

    # ── Public entry point ────────────────────────────────────────────────────

    async def verify_and_grant(
        self,
        request: IapVerifyRequest,
        user_id: uuid.UUID,
        mock: bool = False,
    ) -> IapVerifyResponse:
        """Verify a purchase and grant entitlements.

        Always returns a response — errors are structured responses with
        ``success=false``, never raised as HTTP exceptions.
        """
        platform_key = self._resolve_platform(request.store)
        if platform_key not in self._settings.enabled_payment_platforms_list:
            grant = GrantResult(
                granted=False,
                error_code="PAYMENT_PLATFORM_DISABLED",
                error_message=f"Payment platform '{platform_key}' is disabled",
            )
            return await self._build_response(success=False, grant=grant, user_id=user_id)

        if not self._is_dev:
            return await self._production_verify(request, user_id, platform_key=platform_key)
        return await self._development_verify(request, user_id, platform_key=platform_key, mock=mock)

    # ── Development path ─────────────────────────────────────────────────────

    async def _development_verify(
        self,
        request: IapVerifyRequest,
        user_id: uuid.UUID,
        *,
        platform_key: str,
        mock: bool,
    ) -> IapVerifyResponse:
        """Development-only mock verification.

        Trusts the client payload completely.  Developers and QA can test the
        full purchase flow without App Store / Google Play sandbox accounts.

        NOTE: Never log the transaction_id, purchase_token, or receipt data.
        """
        log.info(
            "iap_dev_verify_start",
            user_id=str(user_id),
            product_id=request.product_id,
            store=request.store,
            mock=mock,
        )

        # 1. Idempotency — skip if mock mode bypasses the check.
        if not mock:
            existing = await self._repo.get_payment_by_transaction_id(request.transaction_id)
            if existing is None and request.purchase_token:
                existing = await self._repo.get_payment_by_purchase_token(request.purchase_token)
            if existing is not None and existing.verified:
                log.info(
                    "iap_already_granted",
                    user_id=str(user_id),
                    product_id=request.product_id,
                )
                grant = GrantResult(
                    granted=False,
                    new_credit_balance=0,
                    payment_id=existing.id,
                )
                return await self._build_response(success=True, grant=grant, user_id=user_id)

        # 2. Look up product.
        product = await self._repo.get_product(platform_key, request.product_id)

        if product is None:
            log.warning(
                "iap_product_not_found",
                user_id=str(user_id),
                platform=platform_key,
                product_id=request.product_id,
            )
            grant = GrantResult(
                granted=False,
                error_code="PRODUCT_NOT_FOUND",
                error_message=f"Product '{request.product_id}' not found for platform '{platform_key}'",
            )
            return await self._build_response(success=False, grant=grant, user_id=user_id)

        # 3. Create unverified payment record.
        payment = await self._repo.create_payment(
            user_id=user_id,
            platform=platform_key,
            product_id=request.product_id,
            transaction_id=request.transaction_id,
            purchase_token=request.purchase_token,
            order_id=request.order_id,
            amount_cents=product.price_cents,
            currency=product.currency,
            raw_receipt={"dev_mode": True, "store": request.store},
        )

        # 4. Grant entitlements.
        grant = await self._grant_product(
            user_id=user_id,
            payment_id=payment.id,
            product=product,
            platform_key=platform_key,
            transaction_id=request.transaction_id,
        )

        # 5. Mark payment verified and return response.
        await self._repo.mark_payment_verified(
            payment_id=payment.id,
            credits_granted=product.credits if product.product_type == "credit_pack" else 0,
            subscription_granted=product.product_type == "subscription",
        )

        log.info(
            "iap_grant_success",
            user_id=str(user_id),
            product_id=request.product_id,
            granted=grant.granted,
            new_credit_balance=grant.new_credit_balance,
        )

        grant.payment_id = payment.id
        return await self._build_response(success=True, grant=grant, user_id=user_id)

    # ── Production path (TODO) ─────────────────────────────────────────────────

    async def _production_verify(
        self,
        request: IapVerifyRequest,
        user_id: uuid.UUID,
        *,
        platform_key: str,
    ) -> IapVerifyResponse:
        """Production IAP verification stub.

        TODO (iOS):
          1. Call App Store Server API v2 to verify the signed notification
             or transaction receipt using `ios_app_store_shared_secret`.
          2. Validate `originalTransactionId` uniqueness to prevent replays.
          3. Check `inAppOwnershipType` is `PURCHASED` or `FAMILY_SHARED`.

        TODO (Android):
          1. Authenticate with the Google Play Developer API using the
             service account JSON from `google_play_service_account_json`.
          2. Call `purchases.products.get` and verify `purchaseState == 0`
             (PURCHASED, not CANCELED or PENDING).
          3. Acknowledge the purchase via `purchases.products.acknowledge`.

        Both platforms:
          - Idempotency: check `transaction_id` / `purchase_token` first.
          - Only grant after server-side verification succeeds.
          - Return ``error_code=RETRY_LATER`` if the store API is down.
        """
        log.warning(
            "iap_production_not_implemented",
            user_id=str(user_id),
            product_id=request.product_id,
            store=request.store,
        )
        grant = GrantResult(
            granted=False,
            error_code="PRODUCTION_NOT_IMPLEMENTED",
            error_message=(
                "Production IAP verification is not yet implemented. "
                "Set APP_ENV=development in your .env to use mock mode, "
                "or implement the store integration (see docstring)."
            ),
        )
        return await self._build_response(success=False, grant=grant, user_id=user_id)

    # ── Entitlement granting ─────────────────────────────────────────────────

    async def _grant_product(
        self,
        user_id: uuid.UUID,
        payment_id: uuid.UUID,
        product,
        platform_key: str,
        transaction_id: str,
    ) -> GrantResult:
        """Grant credits or activate a subscription based on product type."""
        now = datetime.now(timezone.utc)

        if product.product_type == "credit_pack":
            wallet = await self._repo.grant_credits(
                user_id=user_id,
                amount=product.credits,
                payment_id=payment_id,
                description=f"IAP purchase: {product.name}",
            )
            return GrantResult(
                granted=True,
                new_credit_balance=wallet.balance,
            )

        elif product.product_type == "subscription":
            existing = await self._repo.list_user_subscriptions(user_id)
            for sub in existing:
                if sub.status in ("active", "grace_period") and sub.platform == platform_key:
                    await self._repo.expire_subscription(sub.id)

            period_end = now + timedelta(days=30)
            await self._repo.create_subscription(
                user_id=user_id,
                platform=platform_key,
                product_id=product.product_id,
                monthly_quota=product.monthly_quota,
                current_period_start=now,
                current_period_end=period_end,
                original_transaction_id=transaction_id,
                latest_transaction_id=transaction_id,
            )
            return GrantResult(
                granted=True,
                subscription_plan=product.name,
                subscription_active=True,
                subscription_remaining=product.monthly_quota,
            )

        else:
            log.warning(
                "iap_unknown_product_type",
                product_type=product.product_type,
                product_id=product.product_id,
            )
            return GrantResult(
                granted=False,
                error_code="UNKNOWN_PRODUCT_TYPE",
                error_message=f"Unknown product type: {product.product_type}",
            )

    # ── Helpers ──────────────────────────────────────────────────────────────

    def _resolve_platform(self, store: str) -> str:
        """Normalise client 'store' value to our DB platform key."""
        if store in ("app_store", "ios", "ios_app_store"):
            return PLATFORM_IOS
        elif store in ("google_play", "google_play_store", "android"):
            return PLATFORM_GOOGLE_PLAY
        else:
            raise AppException(
                code="INVALID_STORE",
                message=f"Unknown store: {store!r}. Expected 'app_store' or 'google_play'.",
                status_code=400,
            )

    async def _build_entitlements(self, user_id: uuid.UUID, grant: GrantResult) -> EntitlementsPayload:
        """Fetch the user's current entitlement state after a grant."""
        wallet = await self._repo.get_wallet(user_id)
        subscription = await self._repo.get_active_subscription(user_id)

        return EntitlementsPayload(
            credit_balance=wallet.balance if wallet else grant.new_credit_balance,
            subscription_active=subscription is not None,
            subscription_plan=subscription.product_id if subscription else grant.subscription_plan,
            subscription_remaining=subscription.remaining_quota if subscription else grant.subscription_remaining,
        )

    async def _build_response(
        self,
        success: bool,
        grant: GrantResult,
        user_id: uuid.UUID,
    ) -> IapVerifyResponse:
        """Build a structured verify response."""
        entitlements: EntitlementsPayload | None = None

        if success and grant.granted:
            entitlements = await self._build_entitlements(user_id, grant)

        return IapVerifyResponse(
            success=success,
            error_code=grant.error_code,
            error_message=grant.error_message,
            new_credit_balance=grant.new_credit_balance if grant.granted else None,
            entitlements=entitlements,
        )
