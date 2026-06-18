import uuid
from math import ceil

import bcrypt
from fastapi import Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppException
from app.modules.admin.admin_users.schemas import (
    AdminRoleBrief,
    AdminUserCreateRequest,
    AdminUserListFilter,
    AdminUserListResponse,
    AdminUserPayload,
    AdminUserResponse,
    AdminUserUpdateRequest,
    Pagination,
)
from app.modules.admin.audit.service import AdminAuditService
from app.modules.admin.constants import SUPER_ADMIN_ROLE_NAME
from app.modules.admin.models import AdminRole, AdminUser

ADMIN_USER_NOT_FOUND = "ADMIN_USER_NOT_FOUND"
ADMIN_USER_DUPLICATE = "ADMIN_USER_DUPLICATE"
ADMIN_ROLE_NOT_FOUND = "ADMIN_ROLE_NOT_FOUND"
ADMIN_PASSWORD_TOO_LONG = "ADMIN_PASSWORD_TOO_LONG"
LAST_SUPER_ADMIN_DISABLE_DENIED = "LAST_SUPER_ADMIN_DISABLE_DENIED"


class AdminAccountService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_admin_users(self, filters: AdminUserListFilter) -> AdminUserListResponse:
        base_stmt = select(AdminUser).options(selectinload(AdminUser.role))
        base_stmt = self._apply_filters(base_stmt, filters)

        total_stmt = select(func.count()).select_from(AdminUser)
        total_stmt = self._apply_filters(total_stmt, filters)
        total_result = await self.session.execute(total_stmt)
        total = int(total_result.scalar() or 0)

        stmt = (
            base_stmt.order_by(AdminUser.created_at.desc())
            .offset((filters.page - 1) * filters.page_size)
            .limit(filters.page_size)
        )
        result = await self.session.execute(stmt)
        admins = list(result.scalars().all())

        return AdminUserListResponse(
            items=[self._admin_payload(admin) for admin in admins],
            pagination=self._pagination(filters.page, filters.page_size, total),
        )

    async def create_admin_user(
        self,
        *,
        data: AdminUserCreateRequest,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminUserResponse:
        role = await self._get_role_or_404(data.role_id)
        email = data.email.strip().lower()
        await self._ensure_email_unique(email)

        admin_user = AdminUser(
            email=email,
            password_hash=self._hash_password(data.password),
            nickname=data.nickname,
            avatar_url=data.avatar_url,
            role_id=role.id,
            status="active",
        )
        self.session.add(admin_user)
        await self.session.flush()
        await self.session.refresh(admin_user, attribute_names=["role"])

        payload = self._admin_payload(admin_user).model_dump()
        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="admin_user.create",
            target_type="admin_user",
            target_id=admin_user.id,
            before_data=None,
            after_data={"admin_user": payload},
            request=request,
        )
        return AdminUserResponse(admin_user=self._admin_payload(admin_user))

    async def update_admin_user(
        self,
        *,
        admin_user_id: uuid.UUID,
        data: AdminUserUpdateRequest,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminUserResponse:
        admin_user = await self._get_admin_or_404(admin_user_id)
        before = self._admin_payload(admin_user).model_dump()

        updates = data.model_dump(exclude_unset=True)
        if "email" in updates and updates["email"] is not None:
            next_email = str(updates.pop("email")).strip().lower()
            if next_email != admin_user.email:
                await self._ensure_email_unique(next_email, exclude_id=admin_user.id)
            admin_user.email = next_email

        if "password" in updates:
            password = updates.pop("password")
            if password:
                admin_user.password_hash = self._hash_password(password)

        if "role_id" in updates and updates["role_id"] is not None:
            role = await self._get_role_or_404(updates["role_id"])
            admin_user.role_id = role.id

        for key, value in updates.items():
            setattr(admin_user, key, value)

        await self.session.flush()
        await self.session.refresh(admin_user, attribute_names=["role"])

        payload = self._admin_payload(admin_user).model_dump()
        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="admin_user.update",
            target_type="admin_user",
            target_id=admin_user.id,
            before_data={"admin_user": before},
            after_data={"admin_user": payload},
            request=request,
        )
        return AdminUserResponse(admin_user=self._admin_payload(admin_user))

    async def disable_admin_user(
        self,
        *,
        admin_user_id: uuid.UUID,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminUserResponse:
        admin_user = await self._get_admin_or_404(admin_user_id)
        before = self._admin_payload(admin_user).model_dump()

        if self._is_super_admin(admin_user) and await self._active_super_admin_count() <= 1:
            raise AppException(
                LAST_SUPER_ADMIN_DISABLE_DENIED,
                "不能禁用最后一个 super_admin",
                status.HTTP_400_BAD_REQUEST,
            )

        admin_user.status = "disabled"
        await self.session.flush()
        await self.session.refresh(admin_user, attribute_names=["role"])

        payload = self._admin_payload(admin_user).model_dump()
        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="admin_user.disable",
            target_type="admin_user",
            target_id=admin_user.id,
            before_data={"admin_user": before},
            after_data={"admin_user": payload},
            request=request,
        )
        return AdminUserResponse(admin_user=self._admin_payload(admin_user))

    async def _get_admin_or_404(self, admin_user_id: uuid.UUID) -> AdminUser:
        stmt = (
            select(AdminUser)
            .where(AdminUser.id == admin_user_id)
            .options(selectinload(AdminUser.role))
        )
        result = await self.session.execute(stmt)
        admin_user = result.scalar_one_or_none()
        if admin_user is None:
            raise AppException(ADMIN_USER_NOT_FOUND, "管理员不存在", status.HTTP_404_NOT_FOUND)
        return admin_user

    async def _get_role_or_404(self, role_id: uuid.UUID) -> AdminRole:
        result = await self.session.execute(select(AdminRole).where(AdminRole.id == role_id))
        role = result.scalar_one_or_none()
        if role is None:
            raise AppException(ADMIN_ROLE_NOT_FOUND, "角色不存在", status.HTTP_404_NOT_FOUND)
        return role

    async def _ensure_email_unique(self, email: str, exclude_id: uuid.UUID | None = None) -> None:
        stmt = select(AdminUser).where(AdminUser.email == email)
        if exclude_id is not None:
            stmt = stmt.where(AdminUser.id != exclude_id)
        result = await self.session.execute(stmt)
        if result.scalar_one_or_none() is not None:
            raise AppException(ADMIN_USER_DUPLICATE, "管理员邮箱已存在", status.HTTP_409_CONFLICT)

    async def _active_super_admin_count(self) -> int:
        stmt = (
            select(func.count())
            .select_from(AdminUser)
            .join(AdminRole, AdminRole.id == AdminUser.role_id)
            .where(AdminUser.status == "active", AdminRole.name == SUPER_ADMIN_ROLE_NAME)
        )
        result = await self.session.execute(stmt)
        return int(result.scalar() or 0)

    def _apply_filters(self, stmt, filters: AdminUserListFilter):
        if filters.keyword:
            keyword = f"%{filters.keyword.strip().lower()}%"
            stmt = stmt.where(
                or_(
                    func.lower(AdminUser.email).like(keyword),
                    func.lower(AdminUser.nickname).like(keyword),
                ),
            )
        if filters.status:
            stmt = stmt.where(AdminUser.status == filters.status)
        if filters.role_id is not None:
            stmt = stmt.where(AdminUser.role_id == filters.role_id)
        return stmt

    @staticmethod
    def _hash_password(password: str) -> str:
        password_bytes = password.encode("utf-8")
        if len(password_bytes) > 72:
            raise AppException(
                ADMIN_PASSWORD_TOO_LONG,
                "管理员密码不能超过 72 bytes",
                status.HTTP_400_BAD_REQUEST,
            )
        return bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode("utf-8")

    @staticmethod
    def _is_super_admin(admin_user: AdminUser) -> bool:
        role = admin_user.role
        return role is not None and role.name == SUPER_ADMIN_ROLE_NAME

    @staticmethod
    def _pagination(page: int, page_size: int, total: int) -> Pagination:
        return Pagination(page=page, page_size=page_size, total=total, total_pages=ceil(total / page_size) if total else 0)

    @staticmethod
    def _admin_payload(admin_user: AdminUser) -> AdminUserPayload:
        role = admin_user.role
        if role is None:
            raise AppException(ADMIN_ROLE_NOT_FOUND, "管理员必须绑定角色", status.HTTP_409_CONFLICT)
        return AdminUserPayload(
            id=str(admin_user.id),
            email=admin_user.email,
            nickname=admin_user.nickname,
            avatar_url=admin_user.avatar_url,
            role_id=str(role.id),
            role=AdminRoleBrief(
                id=str(role.id),
                name=role.name,
                description=role.description,
            ),
            status=admin_user.status,
            last_login_at=admin_user.last_login_at.isoformat() if admin_user.last_login_at else None,
            created_at=admin_user.created_at.isoformat(),
            updated_at=admin_user.updated_at.isoformat(),
        )