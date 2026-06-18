"""Business logic for user-related operations."""

import uuid

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException, USER_UNAUTHORIZED
from app.modules.users.models import User
from app.modules.users.schemas import UserResponse, EntitlementsResponse, SubscriptionEntitlement
from app.repositories.users import UserRepository
from app.repositories.billing import BillingRepository


class UserService:
    """Orchestrates user-related reads and writes."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._user_repo = UserRepository(session)
        self._billing_repo = BillingRepository(session)

    async def get_or_create_user(
        self,
        user_id: uuid.UUID,
        *,
        email: str | None = None,
        nickname: str | None = None,
        avatar_url: str | None = None,
    ) -> User:
        """Deprecated compatibility helper for legacy Supabase-auth callers.

        New user flows create users explicitly through ``app.modules.auth``.
        """
        user = await self._user_repo.get_or_create(
            user_id,
            email=email,
            nickname=nickname,
            avatar_url=avatar_url,
        )
        await self._billing_repo.create_wallet_if_not_exists(user_id)
        return user

    async def get_current_user(self, user_id: uuid.UUID) -> User:
        """Return an existing self-hosted auth user record."""
        user = await self._user_repo.get_by_id(user_id)
        if user is None:
            raise AppException(USER_UNAUTHORIZED, "User not found", status.HTTP_401_UNAUTHORIZED)
        return user

    async def get_user_response(self, user_id: uuid.UUID) -> UserResponse:
        """Return serialisable user data for GET /v1/me."""
        user = await self.get_current_user(user_id)
        return UserResponse(
            id=user.id,
            email=user.email,
            phone=user.phone,
            nickname=user.nickname,
            avatar_url=user.avatar_url,
            status=user.status,
            email_verified=user.email_verified,
            phone_verified=user.phone_verified,
            last_login_at=user.last_login_at,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )

    async def get_entitlements(self, user_id: uuid.UUID) -> EntitlementsResponse:
        """Return credit balance and subscription status for GET /v1/me/entitlements."""
        wallet = await self._billing_repo.create_wallet_if_not_exists(user_id)
        subscription = await self._billing_repo.get_active_subscription(user_id)

        if subscription is not None:
            sub_info = SubscriptionEntitlement(
                active=True,
                product_id=subscription.product_id,
                monthly_quota=subscription.monthly_quota,
                used_quota=subscription.used_quota,
                remaining_quota=subscription.remaining_quota,
                current_period_end=subscription.current_period_end,
            )
        else:
            sub_info = SubscriptionEntitlement(active=False)

        return EntitlementsResponse(
            credit_balance=wallet.balance,
            subscription=sub_info,
        )
