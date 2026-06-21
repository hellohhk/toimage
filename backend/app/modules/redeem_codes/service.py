from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timezone
from math import ceil

from fastapi import Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.modules.admin.audit.service import AdminAuditService
from app.modules.admin.models import AdminUser
from app.modules.billing.models import CreditTransaction, CreditWallet
from app.modules.redeem_codes.models import RedeemCode
from app.modules.redeem_codes.schemas import (
    Pagination,
    RedeemCodeGenerateRequest,
    RedeemCodeGenerateResponse,
    RedeemCodeListFilter,
    RedeemCodeListResponse,
    RedeemCodePayload,
    RedeemCodeRedeemResponse,
)
from app.modules.users.models import User

REDEEM_CODE_INVALID = "REDEEM_CODE_INVALID"
REDEEM_CODE_USED = "REDEEM_CODE_USED"
REDEEM_CODE_DISABLED = "REDEEM_CODE_DISABLED"
REDEEM_CODE_EXPIRED = "REDEEM_CODE_EXPIRED"
REDEEM_CODE_DISABLE_DENIED = "REDEEM_CODE_DISABLE_DENIED"
REDEEM_CODE_GENERATION_FAILED = "REDEEM_CODE_GENERATION_FAILED"

_CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
_CODE_CHUNK_SIZE = 4
_CODE_CHUNK_COUNT = 3


def normalize_redeem_code(value: str) -> str:
    """Normalize user/admin code input for storage and lookup."""
    return "".join(ch for ch in value.upper() if ch != "-" and not ch.isspace())


def format_redeem_code(value: str) -> str:
    normalized = normalize_redeem_code(value)
    return "-".join(
        normalized[index : index + _CODE_CHUNK_SIZE]
        for index in range(0, len(normalized), _CODE_CHUNK_SIZE)
    )


class RedeemCodeService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def generate_codes(
        self,
        *,
        data: RedeemCodeGenerateRequest,
        admin: AdminUser,
        request: Request | None = None,
    ) -> RedeemCodeGenerateResponse:
        items: list[RedeemCode] = []
        pending_codes: set[str] = set()

        for _ in range(data.count):
            code = await self._generate_unique_code(pending_codes)
            pending_codes.add(code)
            item = RedeemCode(
                code=code,
                credit_amount=data.credit_amount,
                status="unused",
                expires_at=data.expires_at,
                remark=data.remark,
                created_by_admin_id=admin.id,
            )
            self.session.add(item)
            items.append(item)

        try:
            await self.session.flush()
        except IntegrityError as exc:
            raise AppException(
                REDEEM_CODE_GENERATION_FAILED,
                "兑换码生成失败，请重试",
                status.HTTP_409_CONFLICT,
            ) from exc

        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="redeem_code.generate",
            target_type="redeem_code",
            after_data={
                "count": data.count,
                "credit_amount": data.credit_amount,
                "expires_at": data.expires_at.isoformat() if data.expires_at else None,
                "remark": data.remark,
            },
            metadata={"codes": [item.code for item in items]},
            request=request,
        )

        return RedeemCodeGenerateResponse(items=[self._payload(item) for item in items])

    async def list_codes(self, filters: RedeemCodeListFilter) -> RedeemCodeListResponse:
        conditions = []
        now = datetime.now(timezone.utc)

        if filters.status:
            if filters.status == "expired":
                conditions.extend([RedeemCode.status == "unused", RedeemCode.expires_at.is_not(None), RedeemCode.expires_at <= now])
            elif filters.status == "unused":
                conditions.append(RedeemCode.status == "unused")
                conditions.append(or_(RedeemCode.expires_at.is_(None), RedeemCode.expires_at > now))
            else:
                conditions.append(RedeemCode.status == filters.status)

        if filters.keyword:
            keyword = filters.keyword.strip()
            if keyword:
                normalized = normalize_redeem_code(keyword)
                like = f"%{keyword}%"
                code_like = f"%{normalized}%"
                conditions.append(or_(RedeemCode.code.ilike(code_like), RedeemCode.remark.ilike(like), User.email.ilike(like)))

        if filters.expires_at_start:
            conditions.append(RedeemCode.expires_at >= filters.expires_at_start)
        if filters.expires_at_end:
            conditions.append(RedeemCode.expires_at <= filters.expires_at_end)
        if filters.created_at_start:
            conditions.append(RedeemCode.created_at >= filters.created_at_start)
        if filters.created_at_end:
            conditions.append(RedeemCode.created_at <= filters.created_at_end)

        base_stmt = select(RedeemCode, User.email.label("used_by_user_email")).outerjoin(
            User,
            User.id == RedeemCode.used_by_user_id,
        )
        for condition in conditions:
            base_stmt = base_stmt.where(condition)

        total_stmt = select(func.count()).select_from(base_stmt.subquery())
        total_result = await self.session.execute(total_stmt)
        total = int(total_result.scalar() or 0)

        stmt = (
            base_stmt.order_by(RedeemCode.created_at.desc())
            .offset((filters.page - 1) * filters.page_size)
            .limit(filters.page_size)
        )
        result = await self.session.execute(stmt)
        rows = result.all()
        return RedeemCodeListResponse(
            items=[self._payload(item, used_by_user_email=email) for item, email in rows],
            pagination=Pagination(
                page=filters.page,
                pageSize=filters.page_size,
                total=total,
                totalPages=ceil(total / filters.page_size) if total else 0,
            ),
        )

    async def disable_code(
        self,
        *,
        code_id: uuid.UUID,
        admin: AdminUser,
        request: Request | None = None,
    ) -> RedeemCodePayload:
        result = await self.session.execute(
            select(RedeemCode).where(RedeemCode.id == code_id).with_for_update()
        )
        item = result.scalar_one_or_none()
        if item is None:
            raise AppException(REDEEM_CODE_INVALID, "兑换码无效", status.HTTP_404_NOT_FOUND)
        if item.status == "used":
            raise AppException(REDEEM_CODE_DISABLE_DENIED, "已使用兑换码不能禁用", status.HTTP_400_BAD_REQUEST)
        if item.status == "disabled":
            return self._payload(item)

        before_data = {"status": item.status}
        item.status = "disabled"
        await self.session.flush()

        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="redeem_code.disable",
            target_type="redeem_code",
            target_id=item.id,
            before_data=before_data,
            after_data={"status": item.status, "code": item.code},
            request=request,
        )
        return self._payload(item)

    async def redeem_code(self, *, user_id: uuid.UUID, raw_code: str) -> RedeemCodeRedeemResponse:
        normalized = normalize_redeem_code(raw_code)
        if not normalized:
            raise AppException(REDEEM_CODE_INVALID, "兑换码无效", status.HTTP_400_BAD_REQUEST)

        result = await self.session.execute(
            select(RedeemCode).where(RedeemCode.code == normalized).with_for_update()
        )
        item = result.scalar_one_or_none()
        if item is None:
            raise AppException(REDEEM_CODE_INVALID, "兑换码无效", status.HTTP_404_NOT_FOUND)

        now = datetime.now(timezone.utc)
        self._ensure_redeemable(item, now)

        wallet = await self._get_or_create_wallet_for_update(user_id)
        wallet.balance += item.credit_amount
        item.status = "used"
        item.used_by_user_id = user_id
        item.used_at = now

        tx = CreditTransaction(
            user_id=user_id,
            wallet_id=wallet.id,
            type="redeem_code",
            amount=item.credit_amount,
            balance_after=wallet.balance,
            related_redeem_code_id=item.id,
            description=f"兑换码兑换增加 {item.credit_amount} 积分",
            idempotency_key=f"redeem_code:{item.id}",
        )
        self.session.add(tx)

        try:
            await self.session.flush()
        except IntegrityError as exc:
            raise AppException(REDEEM_CODE_USED, "兑换码已被使用", status.HTTP_409_CONFLICT) from exc

        return RedeemCodeRedeemResponse(
            creditAmount=item.credit_amount,
            newCreditBalance=wallet.balance,
            message=f"兑换成功，已增加 {item.credit_amount} 积分",
        )

    async def _generate_unique_code(self, pending_codes: set[str]) -> str:
        for _ in range(20):
            raw = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(_CODE_CHUNK_SIZE * _CODE_CHUNK_COUNT))
            code = normalize_redeem_code(raw)
            if code in pending_codes:
                continue
            existing = await self.session.execute(select(RedeemCode.id).where(RedeemCode.code == code))
            if existing.scalar_one_or_none() is None:
                return code
        raise AppException(
            REDEEM_CODE_GENERATION_FAILED,
            "兑换码生成失败，请重试",
            status.HTTP_409_CONFLICT,
        )

    async def _get_or_create_wallet_for_update(self, user_id: uuid.UUID) -> CreditWallet:
        result = await self.session.execute(
            select(CreditWallet).where(CreditWallet.user_id == user_id).with_for_update()
        )
        wallet = result.scalar_one_or_none()
        if wallet is not None:
            return wallet
        wallet = CreditWallet(user_id=user_id, balance=0)
        self.session.add(wallet)
        await self.session.flush()
        await self.session.refresh(wallet)
        return wallet

    @staticmethod
    def _ensure_redeemable(item: RedeemCode, now: datetime) -> None:
        if item.status == "used":
            raise AppException(REDEEM_CODE_USED, "兑换码已被使用", status.HTTP_409_CONFLICT)
        if item.status == "disabled":
            raise AppException(REDEEM_CODE_DISABLED, "兑换码已失效", status.HTTP_400_BAD_REQUEST)
        if item.expires_at is not None and item.expires_at <= now:
            raise AppException(REDEEM_CODE_EXPIRED, "兑换码已过期", status.HTTP_400_BAD_REQUEST)

    @staticmethod
    def _display_status(item: RedeemCode) -> str:
        if item.status == "unused" and item.expires_at is not None and item.expires_at <= datetime.now(timezone.utc):
            return "expired"
        return item.status

    @classmethod
    def _payload(cls, item: RedeemCode, *, used_by_user_email: str | None = None) -> RedeemCodePayload:
        return RedeemCodePayload(
            id=str(item.id),
            code=format_redeem_code(item.code),
            creditAmount=item.credit_amount,
            status=cls._display_status(item),
            rawStatus=item.status,
            usedByUserId=str(item.used_by_user_id) if item.used_by_user_id else None,
            usedByUserEmail=used_by_user_email,
            usedAt=item.used_at.isoformat() if item.used_at else None,
            expiresAt=item.expires_at.isoformat() if item.expires_at else None,
            remark=item.remark,
            createdByAdminId=str(item.created_by_admin_id) if item.created_by_admin_id else None,
            createdAt=item.created_at.isoformat(),
            updatedAt=item.updated_at.isoformat() if item.updated_at else None,
        )
