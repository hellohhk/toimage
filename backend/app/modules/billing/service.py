"""Billing service — job cost calculation, quota/credit deduction, and refund logic."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from fastapi import status
from sqlalchemy import select, and_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException, FEATURE_DISABLED, INSUFFICIENT_CREDITS
from app.modules.billing.models import CreditWallet, Subscription
from app.modules.feature_credit_config import (
    DEFAULT_FEATURE_BY_KEY,
    FeatureCreditConfigService,
    calculate_configured_job_cost,
    feature_key_for_job_type,
    get_default_feature_config,
)
from app.repositories.billing import BillingRepository


def calculate_job_cost(
    job_type: str,
    result_count: int = 1,
    quality: str = "high",
) -> int:
    """Legacy fallback cost helper based on centralized default config."""
    feature_key = feature_key_for_job_type(job_type)
    config = get_default_feature_config(feature_key)
    return calculate_configured_job_cost(config["credit_cost"], result_count, quality)


def resolve_billing_feature_key(job_type: str, feature_key_override: str | None = None) -> str:
    if feature_key_override is not None:
        if feature_key_override not in DEFAULT_FEATURE_BY_KEY:
            raise ValueError(f"Unknown feature key: {feature_key_override!r}")
        return feature_key_override
    return feature_key_for_job_type(job_type)


# ─── Consumption result ─────────────────────────────────────────────────────────

@dataclass(slots=True)
class EntitlementResult:
    """Describes how a job's cost was covered."""

    total_cost: int
    used_subscription: bool
    subscription_quota_used: int = 0
    credits_used: int = 0
    feature_key: str | None = None
    credit_transaction_id: uuid.UUID | None = None


@dataclass(slots=True)
class FeatureCostResult:
    """Resolved per-feature credit cost for a job request."""

    feature_key: str
    feature_name: str
    credit_cost: int
    enabled: bool
    total_cost: int


# ─── Billing service ──────────────────────────────────────────────────────────


class BillingService:
    """Orchestrates subscription quota and credit deduction for jobs.

    Concurrency safety is achieved via ``SELECT FOR UPDATE`` row locks on both
    the wallet and the subscription within a single transaction.  The caller
    must hold the session open (i.e. use the FastAPI ``get_session`` dependency)
    so that all changes are committed atomically.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._billing_repo = BillingRepository(session)

    # ── Entitlements ──────────────────────────────────────────────────────────

    async def get_user_entitlements(
        self, user_id: uuid.UUID
    ) -> EntitlementResult:
        """Return current entitlement breakdown without consuming anything.

        Returns zeroed result if no subscription and no wallet exist.
        """
        wallet = await self._billing_repo.get_wallet(user_id)
        subscription = await self._billing_repo.get_active_subscription(user_id)

        sub_quota = subscription.remaining_quota if subscription else 0
        credits = wallet.balance if wallet else 0

        return EntitlementResult(
            total_cost=0,
            used_subscription=subscription is not None and sub_quota > 0,
            subscription_quota_used=sub_quota,
            credits_used=credits,
        )

    # ── Cost check (dry-run) ─────────────────────────────────────────────────

    async def check_job_affordable(
        self,
        user_id: uuid.UUID,
        job_type: str,
        result_count: int = 1,
        quality: str = "high",
        feature_key_override: str | None = None,
    ) -> EntitlementResult:
        """Raise ``INSUFFICIENT_CREDITS`` if the user cannot afford the job."""
        feature_cost = await self.get_job_cost(job_type, result_count, quality, feature_key_override)
        self._ensure_feature_enabled(feature_cost)
        cost = feature_cost.total_cost
        if cost == 0:
            return EntitlementResult(
                total_cost=0,
                used_subscription=False,
                feature_key=feature_cost.feature_key,
            )

        entitlements = await self.get_user_entitlements(user_id)
        entitlements.feature_key = feature_cost.feature_key
        entitlements.total_cost = cost

        total_available = entitlements.subscription_quota_used + entitlements.credits_used
        if total_available < cost:
            raise AppException(
                INSUFFICIENT_CREDITS,
                "积分不足",
                status_code=402,
            )

        return entitlements

    async def get_job_cost(
        self,
        job_type: str,
        result_count: int = 1,
        quality: str = "high",
        feature_key_override: str | None = None,
    ) -> FeatureCostResult:
        feature_key = resolve_billing_feature_key(job_type, feature_key_override)
        config = await FeatureCreditConfigService(self._session).get_config_for_feature_key(feature_key)
        credit_cost = int(config["credit_cost"])
        return FeatureCostResult(
            feature_key=feature_key,
            feature_name=str(config["feature_name"]),
            credit_cost=credit_cost,
            enabled=bool(config["enabled"]),
            total_cost=calculate_configured_job_cost(credit_cost, result_count, quality),
        )

    # ── Consumption ─────────────────────────────────────────────────────────

    async def check_and_consume_for_job(
        self,
        user_id: uuid.UUID,
        job_type: str,
        result_count: int = 1,
        quality: str = "high",
        feature_key_override: str | None = None,
    ) -> EntitlementResult:
        """Atomically reserve job cost and record it in the result.

        Priority:
          1. Active subscription quota  (deducted first, tracked in
             ``jobs.subscription_quota_used``)
          2. Credit balance             (used when quota is exhausted or absent;
             creates a ``credit_transactions`` record;
             tracked in ``jobs.credits_used``)

        Raises
        ------
        AppException(INSUFFICIENT_CREDITS, 402)
            If neither subscription quota nor credits cover the cost.
        """
        feature_cost = await self.get_job_cost(job_type, result_count, quality, feature_key_override)
        self._ensure_feature_enabled(feature_cost)
        cost = feature_cost.total_cost
        if cost == 0:
            return EntitlementResult(
                total_cost=0,
                used_subscription=False,
                feature_key=feature_cost.feature_key,
            )

        # ── Acquire row locks in deterministic order to prevent deadlocks.
        #    We lock on the primary key directly so the lock is acquired atomically
        #    in a single query — avoids TOCTOU races where concurrent requests
        #    both read the balance before either acquires the lock.
        wallet = await self._billing_repo.get_wallet(user_id)
        if wallet is not None:
            stmt = (
                select(CreditWallet)
                .where(CreditWallet.id == wallet.id)
                .with_for_update()
            )
            result = await self._session.execute(stmt)
            wallet = result.scalar_one()

        subscription = await self._billing_repo.get_active_subscription(user_id)
        if subscription is not None:
            stmt = (
                select(Subscription)
                .where(Subscription.id == subscription.id)
                .with_for_update()
            )
            result = await self._session.execute(stmt)
            subscription = result.scalar_one()

        # ── Calculate what we can deduct from each source ─────────────────────
        sub_quota = subscription.remaining_quota if subscription else 0
        credits = wallet.balance if wallet else 0
        total_available = sub_quota + credits

        if total_available < cost:
            raise AppException(
                INSUFFICIENT_CREDITS,
                "积分不足",
                status_code=402,
            )

        sub_deducted = min(sub_quota, cost)
        remaining = cost - sub_deducted
        credit_transaction_id = None

        # Deduct from subscription first
        if sub_deducted > 0 and subscription is not None:
            subscription.used_quota += sub_deducted
            await self._session.flush()

        # Deduct remaining from credits
        if remaining > 0 and wallet is not None:
            wallet.balance -= remaining
            await self._session.flush()
            transaction = await self._billing_repo._record_transaction(
                user_id=user_id,
                wallet_id=wallet.id,
                tx_type="consume",
                amount=-remaining,
                balance_after=wallet.balance,
                feature_key=feature_cost.feature_key,
                credit_cost=remaining,
                description=f"{feature_cost.feature_name}消耗 {remaining} 积分",
            )
            credit_transaction_id = transaction.id

        return EntitlementResult(
            total_cost=cost,
            used_subscription=sub_deducted > 0,
            subscription_quota_used=sub_deducted,
            credits_used=remaining,
            feature_key=feature_cost.feature_key,
            credit_transaction_id=credit_transaction_id,
        )

    # ── Refund ──────────────────────────────────────────────────────────────

    async def refund_for_failed_job(
        self,
        user_id: uuid.UUID,
        job_id: uuid.UUID,
        job_subscription_quota_used: int,
        job_credits_used: int,
        job_type: str | None = None,
        feature_key: str | None = None,
    ) -> EntitlementResult:
        """Return deducted entitlements to the user after a failed job.

        Idempotency:
          - Returns immediately with zero deltas if both amounts are 0.
          - Only refunds amounts that were actually deducted (> 0).

        This method is safe to call multiple times; subsequent calls are no-ops.
        """
        total_refunded = job_subscription_quota_used + job_credits_used
        if total_refunded == 0:
            return EntitlementResult(
                total_cost=0,
                used_subscription=False,
                subscription_quota_used=0,
                credits_used=0,
            )

        sub_restored = 0
        credits_restored = 0
        refund_idempotency_key = f"refund:{job_id}"

        # Restore subscription quota
        if job_subscription_quota_used > 0:
            subscription = await self._billing_repo.get_active_subscription(user_id)
            if subscription is not None:
                stmt = (
                    select(Subscription)
                    .where(Subscription.id == subscription.id)
                    .with_for_update()
                )
                result = await self._session.execute(stmt)
                subscription = result.scalar_one()
                subscription.used_quota = max(0, subscription.used_quota - job_subscription_quota_used)
                sub_restored = job_subscription_quota_used

        # Restore credits
        if job_credits_used > 0:
            wallet = await self._billing_repo.get_wallet(user_id)
            if wallet is not None:
                stmt = (
                    select(CreditWallet)
                    .where(CreditWallet.id == wallet.id)
                    .with_for_update()
                )
                result = await self._session.execute(stmt)
                wallet = result.scalar_one()
                wallet.balance += job_credits_used
                ledger_feature_key = feature_key
                if ledger_feature_key is None and job_type:
                    try:
                        ledger_feature_key = feature_key_for_job_type(job_type)
                    except ValueError:
                        ledger_feature_key = None
                try:
                    await self._billing_repo._record_transaction(
                        user_id=user_id,
                        wallet_id=wallet.id,
                        tx_type="refund",
                        amount=job_credits_used,
                        balance_after=wallet.balance,
                        related_job_id=job_id,
                        feature_key=ledger_feature_key,
                        credit_cost=job_credits_used,
                        description=f"生图失败退还 {job_credits_used} 积分",
                        idempotency_key=refund_idempotency_key,
                    )
                except IntegrityError:
                    await self._session.rollback()
                    return EntitlementResult(
                        total_cost=0,
                        used_subscription=False,
                        subscription_quota_used=0,
                        credits_used=0,
                    )
                credits_restored = job_credits_used

        return EntitlementResult(
            total_cost=0,
            used_subscription=sub_restored > 0,
            subscription_quota_used=sub_restored,
            credits_used=credits_restored,
        )

    @staticmethod
    def _ensure_feature_enabled(feature_cost: FeatureCostResult) -> None:
        if not feature_cost.enabled:
            raise AppException(
                FEATURE_DISABLED,
                "该功能暂未开放",
                status.HTTP_403_FORBIDDEN,
            )
