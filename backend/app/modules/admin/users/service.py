import uuid
from datetime import datetime, timezone
from math import ceil
from typing import Any

from fastapi import Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.modules.admin.audit.service import AdminAuditService
from app.modules.admin.models import AdminUser, UserBan
from app.modules.admin.users.schemas import (
    AdminCreditTransactionItem,
    AdminUserDetailResponse,
    AdminUserJobItem,
    AdminUserJobsResponse,
    AdminUserListFilter,
    AdminUserListItem,
    AdminUserListResponse,
    AdminUserTransactionsResponse,
    BanPayload,
    JobStatsPayload,
    Pagination,
    SubscriptionPayload,
    UserAdjustCreditsResponse,
    UserBanResponse,
)
from app.modules.billing.models import CreditTransaction, CreditWallet, Subscription
from app.modules.jobs.models import Job
from app.modules.users.models import User

USER_NOT_FOUND = "USER_NOT_FOUND"
INSUFFICIENT_CREDIT_BALANCE = "INSUFFICIENT_CREDIT_BALANCE"
ADMIN_IDEMPOTENCY_KEY_REQUIRED = "ADMIN_IDEMPOTENCY_KEY_REQUIRED"


class AdminUserService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_users(self, filters: AdminUserListFilter) -> AdminUserListResponse:
        active_ban_exists = self._active_ban_exists()
        active_subscription_exists = self._active_subscription_exists()
        total_jobs = (
            select(func.count(Job.id))
            .where(Job.user_id == User.id)
            .correlate(User)
            .scalar_subquery()
        )

        base_stmt = (
            select(
                User,
                func.coalesce(CreditWallet.balance, 0).label("credit_balance"),
                active_ban_exists.label("is_banned"),
                active_subscription_exists.label("has_subscription"),
                total_jobs.label("total_jobs"),
            )
            .outerjoin(CreditWallet, CreditWallet.user_id == User.id)
        )
        base_stmt = self._apply_user_filters(base_stmt, filters, active_ban_exists, active_subscription_exists)

        total_stmt = select(func.count()).select_from(base_stmt.subquery())
        total_result = await self.session.execute(total_stmt)
        total = int(total_result.scalar() or 0)

        stmt = (
            base_stmt.order_by(User.created_at.desc())
            .offset((filters.page - 1) * filters.page_size)
            .limit(filters.page_size)
        )
        result = await self.session.execute(stmt)
        rows = result.all()

        return AdminUserListResponse(
            items=[
                AdminUserListItem(
                    id=str(user.id),
                    email=user.email,
                    nickname=user.nickname,
                    avatar_url=user.avatar_url,
                    credit_balance=int(credit_balance or 0),
                    subscription_status="active" if has_subscription else None,
                    is_banned=bool(is_banned),
                    total_jobs=int(total_jobs_value or 0),
                    created_at=user.created_at.isoformat(),
                )
                for user, credit_balance, is_banned, has_subscription, total_jobs_value in rows
            ],
            pagination=self._pagination(filters.page, filters.page_size, total),
        )

    async def get_user_detail(self, user_id: uuid.UUID) -> AdminUserDetailResponse:
        user = await self._get_user_or_404(user_id)
        wallet = await self._get_or_create_wallet(user_id)
        subscription = await self._get_current_subscription(user_id)
        ban = await self.get_active_ban(user_id)
        job_stats = await self._get_job_stats(user_id)
        recent_jobs = await self._list_user_jobs(user_id, page=1, page_size=5)
        recent_transactions = await self._list_user_transactions(user_id, page=1, page_size=5)

        return AdminUserDetailResponse(
            user=AdminUserListItem(
                id=str(user.id),
                email=user.email,
                nickname=user.nickname,
                avatar_url=user.avatar_url,
                credit_balance=wallet.balance,
                subscription_status=subscription.status if subscription else None,
                is_banned=ban is not None,
                total_jobs=job_stats.total_jobs,
                created_at=user.created_at.isoformat(),
            ),
            wallet={"id": str(wallet.id), "balance": wallet.balance},
            current_subscription=self._subscription_payload(subscription),
            job_stats=job_stats,
            recent_jobs=recent_jobs,
            recent_transactions=recent_transactions,
            ban_status=self._ban_payload(ban),
        )

    async def ban_user(
        self,
        *,
        user_id: uuid.UUID,
        admin: AdminUser,
        reason: str | None,
        banned_until: datetime | None,
        request: Request | None = None,
    ) -> UserBanResponse:
        await self._get_user_or_404(user_id)
        before_ban = await self.get_active_ban(user_id)
        before_data = {"ban": self._ban_dict(before_ban)}
        if before_ban is not None:
            before_ban.active = False

        ban = UserBan(
            user_id=user_id,
            reason=reason,
            banned_by=admin.id,
            banned_until=banned_until,
            active=True,
        )
        self.session.add(ban)
        await self.session.flush()
        await self.session.refresh(ban)

        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="user.ban",
            target_type="user",
            target_id=user_id,
            before_data=before_data,
            after_data={"ban": self._ban_dict(ban)},
            metadata={"reason": reason},
            request=request,
        )

        return UserBanResponse(user_id=str(user_id), is_banned=True, ban=self._ban_payload(ban))

    async def unban_user(
        self,
        *,
        user_id: uuid.UUID,
        admin: AdminUser,
        reason: str | None,
        request: Request | None = None,
    ) -> UserBanResponse:
        await self._get_user_or_404(user_id)
        ban = await self.get_active_ban(user_id)
        before_data = {"ban": self._ban_dict(ban)}
        if ban is not None:
            ban.active = False
            await self.session.flush()

        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="user.unban",
            target_type="user",
            target_id=user_id,
            before_data=before_data,
            after_data={"ban": None},
            metadata={"reason": reason},
            request=request,
        )

        return UserBanResponse(user_id=str(user_id), is_banned=False, ban=None)

    async def adjust_credits(
        self,
        *,
        user_id: uuid.UUID,
        admin: AdminUser,
        amount: int,
        reason: str,
        idempotency_key: str | None = None,
        request: Request | None = None,
    ) -> UserAdjustCreditsResponse:
        await self._get_user_or_404(user_id)
        normalized_idempotency_key = self._admin_adjust_idempotency_key(admin.id, user_id, idempotency_key)

        existing_transaction = await self._get_admin_adjust_transaction(normalized_idempotency_key)
        if existing_transaction is not None:
            return await self._admin_adjust_replay_response(
                admin=admin,
                user_id=user_id,
                reason=reason,
                idempotency_key=idempotency_key,
                transaction=existing_transaction,
                request=request,
            )

        wallet = await self._get_or_create_wallet_for_update(user_id)
        before_balance = wallet.balance
        after_balance = before_balance + amount
        if after_balance < 0:
            raise AppException(
                INSUFFICIENT_CREDIT_BALANCE,
                "Insufficient credit balance",
                status.HTTP_400_BAD_REQUEST,
            )

        wallet.balance = after_balance
        transaction = CreditTransaction(
            user_id=user_id,
            wallet_id=wallet.id,
            type="admin_adjust",
            amount=amount,
            balance_after=after_balance,
            description=reason,
            idempotency_key=normalized_idempotency_key,
        )
        self.session.add(transaction)
        try:
            await self.session.flush()
        except IntegrityError:
            await self.session.rollback()
            existing_transaction = await self._get_admin_adjust_transaction(normalized_idempotency_key)
            if existing_transaction is not None:
                return await self._admin_adjust_replay_response(
                    admin=admin,
                    user_id=user_id,
                    reason=reason,
                    idempotency_key=idempotency_key,
                    transaction=existing_transaction,
                    request=request,
                )
            raise
        await self.session.refresh(transaction)

        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="credits.adjust",
            target_type="user",
            target_id=user_id,
            before_data={"credit_balance": before_balance},
            after_data={"credit_balance": after_balance, "amount": amount},
            metadata={
                "reason": reason,
                "transaction_id": str(transaction.id),
                "idempotency_key": idempotency_key,
            },
            request=request,
        )

        return UserAdjustCreditsResponse(
            user_id=str(user_id),
            balance=wallet.balance,
            transaction=self._transaction_payload(transaction),
        )

    async def list_user_jobs(
        self,
        user_id: uuid.UUID,
        *,
        page: int,
        page_size: int,
    ) -> AdminUserJobsResponse:
        await self._get_user_or_404(user_id)
        total = await self._count(select(func.count()).select_from(Job).where(Job.user_id == user_id))
        items = await self._list_user_jobs(user_id, page=page, page_size=page_size)
        return AdminUserJobsResponse(items=items, pagination=self._pagination(page, page_size, total))

    async def list_user_transactions(
        self,
        user_id: uuid.UUID,
        *,
        page: int,
        page_size: int,
    ) -> AdminUserTransactionsResponse:
        await self._get_user_or_404(user_id)
        total = await self._count(
            select(func.count()).select_from(CreditTransaction).where(CreditTransaction.user_id == user_id)
        )
        items = await self._list_user_transactions(user_id, page=page, page_size=page_size)
        return AdminUserTransactionsResponse(items=items, pagination=self._pagination(page, page_size, total))

    async def get_active_ban(self, user_id: uuid.UUID) -> UserBan | None:
        now = datetime.now(timezone.utc)
        stmt = (
            select(UserBan)
            .where(
                UserBan.user_id == user_id,
                UserBan.active.is_(True),
                or_(UserBan.banned_until.is_(None), UserBan.banned_until > now),
            )
            .order_by(UserBan.created_at.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def _get_user_or_404(self, user_id: uuid.UUID) -> User:
        result = await self.session.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if user is None:
            raise AppException(USER_NOT_FOUND, "User not found", status.HTTP_404_NOT_FOUND)
        return user

    async def _get_or_create_wallet(self, user_id: uuid.UUID) -> CreditWallet:
        result = await self.session.execute(select(CreditWallet).where(CreditWallet.user_id == user_id))
        wallet = result.scalar_one_or_none()
        if wallet is not None:
            return wallet
        wallet = CreditWallet(user_id=user_id, balance=0)
        self.session.add(wallet)
        await self.session.flush()
        await self.session.refresh(wallet)
        return wallet

    async def _get_or_create_wallet_for_update(self, user_id: uuid.UUID) -> CreditWallet:
        result = await self.session.execute(
            select(CreditWallet)
            .where(CreditWallet.user_id == user_id)
            .with_for_update(),
        )
        wallet = result.scalar_one_or_none()
        if wallet is not None:
            return wallet
        wallet = CreditWallet(user_id=user_id, balance=0)
        self.session.add(wallet)
        await self.session.flush()
        await self.session.refresh(wallet)
        return wallet

    async def _admin_adjust_replay_response(
        self,
        *,
        admin: AdminUser,
        user_id: uuid.UUID,
        reason: str,
        idempotency_key: str | None,
        transaction: CreditTransaction,
        request: Request | None,
    ) -> UserAdjustCreditsResponse:
        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="credits.adjust.idempotent_replay",
            target_type="user",
            target_id=user_id,
            before_data={"credit_balance": transaction.balance_after},
            after_data={
                "credit_balance": transaction.balance_after,
                "amount": transaction.amount,
            },
            metadata={
                "reason": reason,
                "transaction_id": str(transaction.id),
                "idempotency_key": idempotency_key,
            },
            request=request,
        )
        return UserAdjustCreditsResponse(
            user_id=str(user_id),
            balance=transaction.balance_after,
            transaction=self._transaction_payload(transaction),
        )

    async def _get_admin_adjust_transaction(self, idempotency_key: str) -> CreditTransaction | None:
        result = await self.session.execute(
            select(CreditTransaction).where(
                CreditTransaction.type == "admin_adjust",
                CreditTransaction.idempotency_key == idempotency_key,
            ),
        )
        return result.scalar_one_or_none()

    @staticmethod
    def _admin_adjust_idempotency_key(
        admin_user_id: uuid.UUID,
        user_id: uuid.UUID,
        idempotency_key: str | None,
    ) -> str:
        if not idempotency_key:
            raise AppException(
                ADMIN_IDEMPOTENCY_KEY_REQUIRED,
                "idempotency_key is required for admin credit adjustment",
                status.HTTP_400_BAD_REQUEST,
            )
        return f"admin_adjust:{admin_user_id}:{user_id}:{idempotency_key}"

    async def _get_current_subscription(self, user_id: uuid.UUID) -> Subscription | None:
        now = datetime.now(timezone.utc)
        stmt = (
            select(Subscription)
            .where(
                Subscription.user_id == user_id,
                Subscription.status.in_(["active", "grace_period"]),
                Subscription.current_period_end > now,
            )
            .order_by(Subscription.current_period_end.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def _get_job_stats(self, user_id: uuid.UUID) -> JobStatsPayload:
        stmt = select(
            func.count(Job.id).label("total_jobs"),
            func.coalesce(func.sum(self._job_status_case("succeeded")), 0).label("succeeded_jobs"),
            func.coalesce(func.sum(self._job_status_case("failed")), 0).label("failed_jobs"),
            func.coalesce(func.sum(self._job_status_case("processing")), 0).label("processing_jobs"),
        ).where(Job.user_id == user_id)
        result = await self.session.execute(stmt)
        row = result.one()
        return JobStatsPayload(
            total_jobs=int(row.total_jobs or 0),
            succeeded_jobs=int(row.succeeded_jobs or 0),
            failed_jobs=int(row.failed_jobs or 0),
            processing_jobs=int(row.processing_jobs or 0),
        )

    async def _list_user_jobs(self, user_id: uuid.UUID, *, page: int, page_size: int) -> list[AdminUserJobItem]:
        stmt = (
            select(Job)
            .where(Job.user_id == user_id)
            .order_by(Job.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        result = await self.session.execute(stmt)
        return [self._job_payload(job) for job in result.scalars().all()]

    async def _list_user_transactions(
        self,
        user_id: uuid.UUID,
        *,
        page: int,
        page_size: int,
    ) -> list[AdminCreditTransactionItem]:
        stmt = (
            select(CreditTransaction)
            .where(CreditTransaction.user_id == user_id)
            .order_by(CreditTransaction.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        result = await self.session.execute(stmt)
        return [self._transaction_payload(transaction) for transaction in result.scalars().all()]

    async def _count(self, stmt) -> int:
        result = await self.session.execute(stmt)
        return int(result.scalar() or 0)

    def _apply_user_filters(self, stmt, filters, active_ban_exists, active_subscription_exists):
        if filters.keyword:
            keyword = filters.keyword.strip()
            if keyword:
                like = f"%{keyword}%"
                conditions = [User.email.ilike(like), User.nickname.ilike(like)]
                try:
                    conditions.append(User.id == uuid.UUID(keyword))
                except ValueError:
                    pass
                stmt = stmt.where(or_(*conditions))
        if filters.is_banned is not None:
            stmt = stmt.where(active_ban_exists if filters.is_banned else ~active_ban_exists)
        if filters.has_subscription is not None:
            stmt = stmt.where(active_subscription_exists if filters.has_subscription else ~active_subscription_exists)
        if filters.created_at_start is not None:
            stmt = stmt.where(User.created_at >= filters.created_at_start)
        if filters.created_at_end is not None:
            stmt = stmt.where(User.created_at <= filters.created_at_end)
        return stmt

    @staticmethod
    def _active_ban_exists():
        now = datetime.now(timezone.utc)
        return (
            select(UserBan.id)
            .where(
                UserBan.user_id == User.id,
                UserBan.active.is_(True),
                or_(UserBan.banned_until.is_(None), UserBan.banned_until > now),
            )
            .exists()
        )

    @staticmethod
    def _active_subscription_exists():
        now = datetime.now(timezone.utc)
        return (
            select(Subscription.id)
            .where(
                Subscription.user_id == User.id,
                Subscription.status.in_(["active", "grace_period"]),
                Subscription.current_period_end > now,
            )
            .exists()
        )

    @staticmethod
    def _job_status_case(job_status: str):
        from sqlalchemy import case

        return case((Job.status == job_status, 1), else_=0)

    @staticmethod
    def _pagination(page: int, page_size: int, total: int) -> Pagination:
        return Pagination(
            page=page,
            page_size=page_size,
            total=total,
            total_pages=ceil(total / page_size) if total else 0,
        )

    @staticmethod
    def _subscription_payload(subscription: Subscription | None) -> SubscriptionPayload | None:
        if subscription is None:
            return None
        return SubscriptionPayload(
            id=str(subscription.id),
            platform=subscription.platform,
            product_id=subscription.product_id,
            status=subscription.status,
            monthly_quota=subscription.monthly_quota,
            used_quota=subscription.used_quota,
            remaining_quota=subscription.remaining_quota,
            current_period_start=subscription.current_period_start.isoformat(),
            current_period_end=subscription.current_period_end.isoformat(),
        )

    @staticmethod
    def _ban_payload(ban: UserBan | None) -> BanPayload | None:
        if ban is None:
            return None
        return BanPayload(
            id=str(ban.id),
            reason=ban.reason,
            banned_by=str(ban.banned_by) if ban.banned_by else None,
            banned_until=ban.banned_until.isoformat() if ban.banned_until else None,
            active=ban.active,
            created_at=ban.created_at.isoformat(),
        )

    @classmethod
    def _ban_dict(cls, ban: UserBan | None) -> dict[str, Any] | None:
        payload = cls._ban_payload(ban)
        return payload.model_dump() if payload else None

    @staticmethod
    def _job_payload(job: Job) -> AdminUserJobItem:
        return AdminUserJobItem(
            id=str(job.id),
            type=job.type,
            status=job.status,
            prompt=job.prompt,
            credits_cost=job.credits_cost,
            subscription_quota_used=job.subscription_quota_used,
            credits_used=job.credits_used,
            created_at=job.created_at.isoformat(),
            updated_at=job.updated_at.isoformat() if job.updated_at else None,
            started_at=job.started_at.isoformat() if job.started_at else None,
            finished_at=job.finished_at.isoformat() if job.finished_at else None,
            error_code=job.error_code,
            error_message=job.error_message,
        )

    @staticmethod
    def _transaction_payload(transaction: CreditTransaction) -> AdminCreditTransactionItem:
        return AdminCreditTransactionItem(
            id=str(transaction.id),
            type=transaction.type,
            amount=transaction.amount,
            balance_after=transaction.balance_after,
            related_job_id=str(transaction.related_job_id) if transaction.related_job_id else None,
            related_payment_id=str(transaction.related_payment_id) if transaction.related_payment_id else None,
            related_redeem_code_id=str(transaction.related_redeem_code_id) if transaction.related_redeem_code_id else None,
            feature_key=transaction.feature_key,
            credit_cost=transaction.credit_cost,
            description=transaction.description,
            created_at=transaction.created_at.isoformat(),
        )
