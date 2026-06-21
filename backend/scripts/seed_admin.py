"""
Seed script for admin roles, permissions, and the first super admin.

Usage (from backend directory):
    ADMIN_EMAIL=admin@example.com ADMIN_PASSWORD=change-me python -m scripts.seed_admin

PowerShell:
    $env:ADMIN_EMAIL="admin@example.com"
    $env:ADMIN_PASSWORD="change-me"
    python -m scripts.seed_admin
"""

import asyncio
import os
import sys
from pathlib import Path

import bcrypt
from sqlalchemy import select

# Make app package importable when the script is run directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import AsyncSessionLocal
from app.modules.admin.models import (
    AdminPermission,
    AdminRole,
    AdminRolePermission,
    AdminUser,
)

PERMISSIONS: list[dict[str, str]] = [
    {"code": "dashboard:view", "name": "View dashboard", "module": "dashboard"},
    {"code": "users:view", "name": "View users", "module": "users"},
    {"code": "users:update", "name": "Update users", "module": "users"},
    {"code": "users:ban", "name": "Ban users", "module": "users"},
    {"code": "users:unban", "name": "Unban users", "module": "users"},
    {"code": "credits:view", "name": "View credits", "module": "credits"},
    {"code": "credits:adjust", "name": "Adjust credits", "module": "credits"},
    {"code": "redeem_codes:view", "name": "View redeem codes", "module": "redeem_codes"},
    {"code": "redeem_codes:create", "name": "Create redeem codes", "module": "redeem_codes"},
    {"code": "redeem_codes:disable", "name": "Disable redeem codes", "module": "redeem_codes"},
    {"code": "subscriptions:view", "name": "View subscriptions", "module": "subscriptions"},
    {"code": "subscriptions:update", "name": "Update subscriptions", "module": "subscriptions"},
    {"code": "jobs:view", "name": "View jobs", "module": "jobs"},
    {"code": "jobs:retry", "name": "Retry jobs", "module": "jobs"},
    {"code": "jobs:cancel", "name": "Cancel jobs", "module": "jobs"},
    {"code": "jobs:refund", "name": "Refund jobs", "module": "jobs"},
    {"code": "assets:view", "name": "View assets", "module": "assets"},
    {"code": "assets:delete", "name": "Delete assets", "module": "assets"},
    {"code": "payments:view", "name": "View payments", "module": "payments"},
    {"code": "payments:recheck", "name": "Recheck payments", "module": "payments"},
    {"code": "payments:repair_grant", "name": "Repair payment grants", "module": "payments"},
    {"code": "products:view", "name": "View products", "module": "products"},
    {"code": "products:create", "name": "Create products", "module": "products"},
    {"code": "products:update", "name": "Update products", "module": "products"},
    {"code": "products:disable", "name": "Disable products", "module": "products"},
    {"code": "products:delete", "name": "Delete products", "module": "products"},
    {"code": "style_presets:view", "name": "View style presets", "module": "style_presets"},
    {"code": "style_presets:create", "name": "Create style presets", "module": "style_presets"},
    {"code": "style_presets:update", "name": "Update style presets", "module": "style_presets"},
    {"code": "style_presets:delete", "name": "Delete style presets", "module": "style_presets"},
    {"code": "configs:view", "name": "View configs", "module": "configs"},
    {"code": "configs:update", "name": "Update configs", "module": "configs"},
    {"code": "announcements:view", "name": "View announcements", "module": "announcements"},
    {"code": "announcements:create", "name": "Create announcements", "module": "announcements"},
    {"code": "announcements:update", "name": "Update announcements", "module": "announcements"},
    {"code": "announcements:delete", "name": "Delete announcements", "module": "announcements"},
    {"code": "admins:view", "name": "View admins", "module": "admins"},
    {"code": "admins:create", "name": "Create admins", "module": "admins"},
    {"code": "admins:update", "name": "Update admins", "module": "admins"},
    {"code": "admins:disable", "name": "Disable admins", "module": "admins"},
    {"code": "roles:manage", "name": "Manage roles", "module": "roles"},
    {"code": "audit_logs:view", "name": "View audit logs", "module": "audit_logs"},
]

ALL_PERMISSION_CODES = {permission["code"] for permission in PERMISSIONS}

READ_ONLY_PERMISSION_CODES = {
    code for code in ALL_PERMISSION_CODES if code.endswith(":view")
}

ROLE_SPECS: dict[str, dict[str, object]] = {
    "super_admin": {
        "description": "Full system administrator",
        "permissions": "all",
    },
    "operator": {
        "description": "Daily content and operation manager",
        "permissions": {
            "dashboard:view",
            "users:view",
            "jobs:view",
            "assets:view",
            "style_presets:view",
            "style_presets:create",
            "style_presets:update",
            "style_presets:delete",
            "announcements:view",
            "announcements:create",
            "announcements:update",
            "announcements:delete",
        },
    },
    "finance": {
        "description": "Finance, billing, credit, and subscription manager",
        "permissions": {
            "dashboard:view",
            "payments:view",
            "payments:recheck",
            "payments:repair_grant",
            "credits:view",
            "credits:adjust",
            "redeem_codes:view",
            "redeem_codes:create",
            "redeem_codes:disable",
            "subscriptions:view",
            "subscriptions:update",
        },
    },
    "support": {
        "description": "Customer support operator",
        "permissions": {
            "users:view",
            "jobs:view",
            "credits:adjust",
            "redeem_codes:view",
            "jobs:refund",
        },
    },
    "auditor": {
        "description": "Read-only auditor",
        "permissions": READ_ONLY_PERMISSION_CODES | {"audit_logs:view"},
    },
}


def hash_password(password: str) -> str:
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > 72:
        raise ValueError("ADMIN_PASSWORD must be 72 bytes or fewer for bcrypt")
    return bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode("utf-8")


def get_first_admin_credentials() -> tuple[str, str]:
    email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    password = os.getenv("ADMIN_PASSWORD", "")

    missing = []
    if not email:
        missing.append("ADMIN_EMAIL")
    if not password:
        missing.append("ADMIN_PASSWORD")
    if missing:
        names = ", ".join(missing)
        raise RuntimeError(f"Missing required environment variables: {names}")

    return email, password


async def get_or_create_permission(session, spec: dict[str, str]) -> AdminPermission:
    result = await session.execute(
        select(AdminPermission).where(AdminPermission.code == spec["code"]),
    )
    permission = result.scalar_one_or_none()

    if permission:
        permission.name = spec["name"]
        permission.module = spec["module"]
        permission.description = spec.get("description")
        return permission

    permission = AdminPermission(**spec)
    session.add(permission)
    await session.flush()
    return permission


async def get_or_create_role(session, name: str, description: str) -> AdminRole:
    result = await session.execute(select(AdminRole).where(AdminRole.name == name))
    role = result.scalar_one_or_none()

    if role:
        role.description = description
        return role

    role = AdminRole(name=name, description=description)
    session.add(role)
    await session.flush()
    return role


async def ensure_role_permission(session, role: AdminRole, permission: AdminPermission) -> bool:
    result = await session.execute(
        select(AdminRolePermission).where(
            AdminRolePermission.role_id == role.id,
            AdminRolePermission.permission_id == permission.id,
        ),
    )
    existing = result.scalar_one_or_none()
    if existing:
        return False

    session.add(AdminRolePermission(role_id=role.id, permission_id=permission.id))
    return True


async def get_or_create_super_admin(
    session,
    email: str,
    password: str,
    super_admin_role: AdminRole,
) -> tuple[AdminUser, bool]:
    result = await session.execute(select(AdminUser).where(AdminUser.email == email))
    admin = result.scalar_one_or_none()

    if admin:
        admin.role_id = super_admin_role.id
        admin.status = "active"
        return admin, False

    admin = AdminUser(
        email=email,
        password_hash=hash_password(password),
        nickname="Super Admin",
        role_id=super_admin_role.id,
        status="active",
    )
    session.add(admin)
    await session.flush()
    return admin, True


async def seed_admin() -> None:
    admin_email, admin_password = get_first_admin_credentials()

    async with AsyncSessionLocal() as session:
        permission_by_code = {}
        for spec in PERMISSIONS:
            permission = await get_or_create_permission(session, spec)
            permission_by_code[permission.code] = permission

        role_by_name = {}
        role_permission_counts = {}
        for role_name, role_spec in ROLE_SPECS.items():
            role = await get_or_create_role(
                session,
                role_name,
                str(role_spec["description"]),
            )
            role_by_name[role_name] = role

            requested_permissions = role_spec["permissions"]
            if requested_permissions == "all":
                permission_codes = ALL_PERMISSION_CODES
            else:
                permission_codes = set(requested_permissions)

            for code in sorted(permission_codes):
                permission = permission_by_code[code]
                await ensure_role_permission(session, role, permission)
            role_permission_counts[role_name] = len(permission_codes)

        admin, admin_created = await get_or_create_super_admin(
            session,
            admin_email,
            admin_password,
            role_by_name["super_admin"],
        )

        await session.commit()

    action = "created" if admin_created else "updated"
    print("\nAdmin seed completed.")
    print(f"  permissions: {len(PERMISSIONS)}")
    print("  roles:")
    for role_name in ROLE_SPECS:
        print(f"    - {role_name}: {role_permission_counts[role_name]} permissions")
    print(f"  default admin: {admin.email} ({action}, role=super_admin)")


if __name__ == "__main__":
    asyncio.run(seed_admin())
