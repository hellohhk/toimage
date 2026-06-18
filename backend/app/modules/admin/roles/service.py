import uuid
from collections import defaultdict

from fastapi import Request, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppException
from app.modules.admin.audit.service import AdminAuditService
from app.modules.admin.models import AdminPermission, AdminRole, AdminRolePermission, AdminUser
from app.modules.admin.roles.schemas import (
    PermissionListResponse,
    PermissionModulePayload,
    PermissionPayload,
    RoleCreateRequest,
    RoleListResponse,
    RolePayload,
    RolePermissionsUpdateRequest,
    RoleResponse,
    RoleUpdateRequest,
)

ROLE_NOT_FOUND = "ROLE_NOT_FOUND"
ROLE_DUPLICATE = "ROLE_DUPLICATE"
PERMISSION_NOT_FOUND = "PERMISSION_NOT_FOUND"


class AdminRoleService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_roles(self) -> RoleListResponse:
        stmt = (
            select(AdminRole)
            .options(
                selectinload(AdminRole.role_permissions).selectinload(AdminRolePermission.permission),
                selectinload(AdminRole.users),
            )
            .order_by(AdminRole.created_at.desc())
        )
        result = await self.session.execute(stmt)
        roles = list(result.scalars().all())
        return RoleListResponse(items=[self._role_payload(role) for role in roles])

    async def create_role(
        self,
        *,
        data: RoleCreateRequest,
        admin: AdminUser,
        request: Request | None = None,
    ) -> RoleResponse:
        name = data.name.strip()
        await self._ensure_role_name_unique(name)

        role = AdminRole(name=name, description=data.description)
        self.session.add(role)
        await self.session.flush()
        role = await self._get_role_or_404(role.id)

        payload = self._role_payload(role).model_dump()
        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="role.create",
            target_type="admin_role",
            target_id=role.id,
            before_data=None,
            after_data={"role": payload},
            request=request,
        )
        return RoleResponse(role=self._role_payload(role))

    async def update_role(
        self,
        *,
        role_id: uuid.UUID,
        data: RoleUpdateRequest,
        admin: AdminUser,
        request: Request | None = None,
    ) -> RoleResponse:
        role = await self._get_role_or_404(role_id)
        before = self._role_payload(role).model_dump()

        updates = data.model_dump(exclude_unset=True)
        if "name" in updates and updates["name"] is not None:
            next_name = str(updates.pop("name")).strip()
            if next_name != role.name:
                await self._ensure_role_name_unique(next_name, exclude_id=role.id)
            role.name = next_name
        for key, value in updates.items():
            setattr(role, key, value)

        await self.session.flush()
        await self.session.refresh(role)
        role = await self._get_role_or_404(role.id)

        payload = self._role_payload(role).model_dump()
        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="role.update",
            target_type="admin_role",
            target_id=role.id,
            before_data={"role": before},
            after_data={"role": payload},
            request=request,
        )
        return RoleResponse(role=self._role_payload(role))

    async def list_permissions(self) -> PermissionListResponse:
        result = await self.session.execute(
            select(AdminPermission).order_by(AdminPermission.module.asc(), AdminPermission.code.asc()),
        )
        permissions = list(result.scalars().all())
        grouped: dict[str, list[PermissionPayload]] = defaultdict(list)
        for permission in permissions:
            grouped[permission.module].append(self._permission_payload(permission))

        return PermissionListResponse(
            modules=[
                PermissionModulePayload(module=module, permissions=items)
                for module, items in sorted(grouped.items(), key=lambda item: item[0])
            ],
        )

    async def update_role_permissions(
        self,
        *,
        role_id: uuid.UUID,
        data: RolePermissionsUpdateRequest,
        admin: AdminUser,
        request: Request | None = None,
    ) -> RoleResponse:
        role = await self._get_role_or_404(role_id)
        before = self._role_payload(role).model_dump()
        next_codes = sorted(set(data.permission_codes))

        permission_result = await self.session.execute(
            select(AdminPermission).where(AdminPermission.code.in_(next_codes)),
        )
        permissions = list(permission_result.scalars().all())
        permission_by_code = {permission.code: permission for permission in permissions}
        missing_codes = sorted(set(next_codes) - set(permission_by_code))
        if missing_codes:
            raise AppException(
                PERMISSION_NOT_FOUND,
                f"权限不存在: {', '.join(missing_codes)}",
                status.HTTP_404_NOT_FOUND,
            )

        await self.session.execute(delete(AdminRolePermission).where(AdminRolePermission.role_id == role.id))
        for code in next_codes:
            self.session.add(AdminRolePermission(role_id=role.id, permission_id=permission_by_code[code].id))

        await self.session.flush()
        role = await self._get_role_or_404(role.id)
        payload = self._role_payload(role).model_dump()

        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="role.permissions.update",
            target_type="admin_role",
            target_id=role.id,
            before_data={"role": before},
            after_data={"role": payload},
            request=request,
        )
        return RoleResponse(role=self._role_payload(role))

    async def _get_role_or_404(self, role_id: uuid.UUID) -> AdminRole:
        stmt = (
            select(AdminRole)
            .where(AdminRole.id == role_id)
            .options(
                selectinload(AdminRole.role_permissions).selectinload(AdminRolePermission.permission),
                selectinload(AdminRole.users),
            )
        )
        result = await self.session.execute(stmt)
        role = result.scalar_one_or_none()
        if role is None:
            raise AppException(ROLE_NOT_FOUND, "角色不存在", status.HTTP_404_NOT_FOUND)
        return role

    async def _ensure_role_name_unique(self, name: str, exclude_id: uuid.UUID | None = None) -> None:
        stmt = select(AdminRole).where(AdminRole.name == name)
        if exclude_id is not None:
            stmt = stmt.where(AdminRole.id != exclude_id)
        result = await self.session.execute(stmt)
        if result.scalar_one_or_none() is not None:
            raise AppException(ROLE_DUPLICATE, "角色名称已存在", status.HTTP_409_CONFLICT)

    @staticmethod
    def _permission_payload(permission: AdminPermission) -> PermissionPayload:
        return PermissionPayload(
            id=str(permission.id),
            code=permission.code,
            name=permission.name,
            module=permission.module,
            description=permission.description,
        )

    @staticmethod
    def _role_payload(role: AdminRole) -> RolePayload:
        return RolePayload(
            id=str(role.id),
            name=role.name,
            description=role.description,
            permission_codes=sorted(
                role_permission.permission.code
                for role_permission in role.role_permissions
                if role_permission.permission is not None
            ),
            user_count=len(role.users),
            created_at=role.created_at.isoformat(),
        )