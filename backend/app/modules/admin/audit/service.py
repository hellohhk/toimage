import uuid
from math import ceil
from typing import Any

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.audit.schemas import (
    AdminAuditLogFilter,
    AdminAuditLogItem,
    AdminAuditLogListResponse,
    Pagination,
)
from app.modules.admin.models import AdminAuditLog
from app.modules.admin.security import redact_sensitive_data


class AdminAuditService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def log_action(
        self,
        *,
        admin_user_id: uuid.UUID | str | None,
        action: str,
        target_type: str | None = None,
        target_id: uuid.UUID | str | None = None,
        before_data: dict[str, Any] | None = None,
        after_data: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
        request: Request | None = None,
    ) -> AdminAuditLog:
        ip_address = self._get_ip_address(request)
        user_agent = request.headers.get("user-agent") if request else None

        log = AdminAuditLog(
            admin_user_id=self._coerce_uuid(admin_user_id),
            action=action,
            target_type=target_type,
            target_id=self._coerce_uuid(target_id),
            ip_address=ip_address,
            user_agent=user_agent,
            before_data=redact_sensitive_data(before_data),
            after_data=redact_sensitive_data(after_data),
            metadata_json=redact_sensitive_data(metadata),
        )
        self.session.add(log)
        await self.session.flush()
        return log

    async def list_logs(self, filters: AdminAuditLogFilter) -> AdminAuditLogListResponse:
        conditions = []
        if filters.admin_user_id is not None:
            conditions.append(AdminAuditLog.admin_user_id == filters.admin_user_id)
        if filters.action:
            conditions.append(AdminAuditLog.action == filters.action)
        if filters.target_type:
            conditions.append(AdminAuditLog.target_type == filters.target_type)
        if filters.target_id is not None:
            conditions.append(AdminAuditLog.target_id == filters.target_id)
        if filters.created_at_start is not None:
            conditions.append(AdminAuditLog.created_at >= filters.created_at_start)
        if filters.created_at_end is not None:
            conditions.append(AdminAuditLog.created_at <= filters.created_at_end)

        total_stmt = select(func.count()).select_from(AdminAuditLog)
        data_stmt = select(AdminAuditLog)
        for condition in conditions:
            total_stmt = total_stmt.where(condition)
            data_stmt = data_stmt.where(condition)

        total_result = await self.session.execute(total_stmt)
        total = int(total_result.scalar() or 0)
        offset = (filters.page - 1) * filters.page_size

        data_stmt = (
            data_stmt.order_by(AdminAuditLog.created_at.desc())
            .offset(offset)
            .limit(filters.page_size)
        )
        result = await self.session.execute(data_stmt)
        logs = list(result.scalars().all())

        return AdminAuditLogListResponse(
            items=[self._serialize_log(log) for log in logs],
            pagination=Pagination(
                page=filters.page,
                page_size=filters.page_size,
                total=total,
                total_pages=ceil(total / filters.page_size) if total else 0,
            ),
        )

    @staticmethod
    def _serialize_log(log: AdminAuditLog) -> AdminAuditLogItem:
        return AdminAuditLogItem(
            id=str(log.id),
            admin_user_id=str(log.admin_user_id) if log.admin_user_id else None,
            action=log.action,
            target_type=log.target_type,
            target_id=str(log.target_id) if log.target_id else None,
            ip_address=log.ip_address,
            user_agent=log.user_agent,
            before_data=redact_sensitive_data(log.before_data),
            after_data=redact_sensitive_data(log.after_data),
            metadata=redact_sensitive_data(log.metadata_json),
            created_at=log.created_at.isoformat(),
        )

    @staticmethod
    def _coerce_uuid(value: uuid.UUID | str | None) -> uuid.UUID | None:
        if value is None or isinstance(value, uuid.UUID):
            return value
        return uuid.UUID(str(value))

    @staticmethod
    def _get_ip_address(request: Request | None) -> str | None:
        if request is None:
            return None

        forwarded_for = request.headers.get("x-forwarded-for")
        if forwarded_for:
            return forwarded_for.split(",", maxsplit=1)[0].strip() or None

        real_ip = request.headers.get("x-real-ip")
        if real_ip:
            return real_ip.strip() or None

        return request.client.host if request.client else None