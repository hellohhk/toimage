import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import bcrypt
import pytest

from app.core.config import get_settings
from app.core.security import create_access_token
from app.modules.admin.auth.service import create_admin_jwt
from app.modules.admin.constants import ADMIN_FORBIDDEN
from app.modules.admin.jobs.service import AdminJobService
from app.modules.admin.models import AdminPermission, AdminRole, AdminRolePermission, AdminUser
from app.modules.admin.roles.schemas import RolePermissionsUpdateRequest
from app.modules.admin.roles.service import AdminRoleService
from app.modules.billing.service import EntitlementResult
from tests.conftest import mock_job


def mock_admin(
    admin_id: uuid.UUID | None = None,
    *,
    role_name: str = "operator",
    permissions: list[str] | None = None,
    status: str = "active",
) -> AdminUser:
    admin = MagicMock(spec=AdminUser)
    admin.id = admin_id or uuid.uuid4()
    admin.email = "admin@example.com"
    admin.role_id = uuid.uuid4()
    admin.status = status
    admin.password_hash = hash_password("correct-password")
    admin.nickname = "Admin"
    admin.avatar_url = None
    admin.last_login_at = None
    admin.created_at = datetime.now(timezone.utc)
    admin.updated_at = datetime.now(timezone.utc)
    permission_items = []
    for code in permissions or []:
        permission = MagicMock()
        permission.code = code
        role_permission = MagicMock()
        role_permission.permission = permission
        permission_items.append(role_permission)
    admin.role = MagicMock(spec=AdminRole)
    admin.role.name = role_name
    admin.role.role_permissions = permission_items
    return admin


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def auth_headers(admin: AdminUser) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_admin_jwt(admin)}"}


def list_response(items: list[dict] | None = None, total: int | None = None) -> MagicMock:
    items = items or []
    return MagicMock(
        model_dump=lambda: {
            "items": items,
            "pagination": {
                "page": 1,
                "page_size": 20,
                "total": len(items) if total is None else total,
                "total_pages": 1 if (len(items) if total is None else total) else 0,
            },
        },
    )


def admin_user_item(admin_id: uuid.UUID | None = None) -> dict:
    admin_id = admin_id or uuid.uuid4()
    role_id = uuid.uuid4()
    now = datetime.now(timezone.utc).isoformat()
    return {
        "id": str(admin_id),
        "email": "ops@example.com",
        "nickname": "Ops",
        "avatar_url": None,
        "role_id": str(role_id),
        "role": {"id": str(role_id), "name": "operator", "description": None},
        "status": "active",
        "last_login_at": None,
        "created_at": now,
        "updated_at": now,
    }


def user_list_item(user_id: uuid.UUID | None = None) -> dict:
    user_id = user_id or uuid.uuid4()
    return {
        "id": str(user_id),
        "email": "alice@example.com",
        "nickname": "Alice",
        "avatar_url": None,
        "credit_balance": 100,
        "subscription_status": None,
        "is_banned": False,
        "total_jobs": 2,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def ban_payload(user_id: uuid.UUID, admin_id: uuid.UUID) -> dict:
    return {
        "user_id": str(user_id),
        "is_banned": True,
        "ban": {
            "id": str(uuid.uuid4()),
            "reason": "spam",
            "banned_by": str(admin_id),
            "banned_until": None,
            "active": True,
            "created_at": datetime.now(timezone.utc).isoformat(),
        },
    }


def transaction_item(user_id: uuid.UUID) -> dict:
    return {
        "user_id": str(user_id),
        "balance": 150,
        "transaction": {
            "id": str(uuid.uuid4()),
            "type": "admin_adjust",
            "amount": 50,
            "balance_after": 150,
            "related_job_id": None,
            "related_payment_id": None,
            "description": "manual grant",
            "created_at": datetime.now(timezone.utc).isoformat(),
        },
    }


def job_list_item(job_id: uuid.UUID | None = None, user_id: uuid.UUID | None = None) -> dict:
    return {
        "id": str(job_id or uuid.uuid4()),
        "user_id": str(user_id or uuid.uuid4()),
        "user_email": "alice@example.com",
        "type": "text_to_image",
        "status": "succeeded",
        "prompt": "a cat",
        "thumbnail_url": None,
        "credits_cost": 2,
        "credits_used": 2,
        "subscription_quota_used": 0,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "error_message": None,
    }


def product_payload(product_id: uuid.UUID | None = None, *, active: bool = True) -> dict:
    return {
        "id": str(product_id or uuid.uuid4()),
        "platform": "android",
        "product_id": "credits_100",
        "name": "100 credits",
        "product_type": "credit_pack",
        "credits": 100,
        "monthly_quota": 0,
        "price_cents": 999,
        "currency": "USD",
        "active": active,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


class TestAdminAuthBackend:
    @patch("app.modules.admin.auth.router.AdminAuditService.log_action", new_callable=AsyncMock)
    @patch("app.modules.admin.auth.service.AdminAuthService.get_admin_by_email")
    def test_admin_login_success(self, mock_get_admin, mock_log_action, client):
        admin = mock_admin(role_name="super_admin", permissions=["admins:view"])
        mock_get_admin.return_value = admin

        response = client.post(
            "/v1/admin/auth/login",
            json={"email": "admin@example.com", "password": "correct-password"},
        )

        assert response.status_code == 200, response.json()
        data = response.json()["data"]
        assert data["token_type"] == "bearer"
        assert data["access_token"]
        assert data["admin"]["email"] == "admin@example.com"
        assert data["admin"]["role"] == "super_admin"
        mock_log_action.assert_awaited_once()

    @patch("app.modules.admin.auth.service.AdminAuthService.get_admin_by_email")
    def test_admin_login_wrong_password(self, mock_get_admin, client):
        mock_get_admin.return_value = mock_admin()

        response = client.post(
            "/v1/admin/auth/login",
            json={"email": "admin@example.com", "password": "wrong-password"},
        )

        assert response.status_code == 401
        assert response.json()["error"]["code"] == "ADMIN_UNAUTHORIZED"

    @patch("app.modules.admin.auth.service.AdminAuthService.get_admin_by_email")
    def test_disabled_admin_cannot_login(self, mock_get_admin, client):
        mock_get_admin.return_value = mock_admin(status="disabled")

        response = client.post(
            "/v1/admin/auth/login",
            json={"email": "admin@example.com", "password": "correct-password"},
        )

        assert response.status_code == 403
        assert response.json()["error"]["code"] == "ADMIN_DISABLED"

    def test_unauthenticated_admin_route_is_rejected(self, client):
        response = client.get("/v1/admin/admin-users")

        assert response.status_code == 401
        assert response.json()["error"]["code"] == "ADMIN_UNAUTHORIZED"

    def test_user_token_cannot_access_admin_routes(self, client):
        user_token = create_access_token(
            {"sub": str(uuid.uuid4()), "email": "user@example.com"},
            get_settings().supabase_jwt_secret,
        )

        response = client.get(
            "/v1/admin/admin-users",
            headers={"Authorization": f"Bearer {user_token}"},
        )

        assert response.status_code == 401
        assert response.json()["error"]["code"] == "ADMIN_UNAUTHORIZED"

    def test_admin_page_size_is_capped(self, client):
        admin = mock_admin(permissions=["users:view"])

        with (
            patch("app.modules.admin.dependencies._load_admin", return_value=admin),
            patch("app.modules.admin.dependencies.get_admin_permissions", return_value={"users:view"}),
        ):
            response = client.get("/v1/admin/users?page_size=1000", headers=auth_headers(admin))

        assert response.status_code == 422

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    def test_no_permission_returns_admin_forbidden(self, mock_load_admin, mock_get_permissions, client):
        admin = mock_admin(permissions=[])
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = set()

        response = client.get("/v1/admin/admin-users", headers=auth_headers(admin))

        assert response.status_code == 403
        assert response.json()["error"]["code"] == ADMIN_FORBIDDEN

    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.admin_users.service.AdminAccountService.list_admin_users")
    def test_super_admin_can_access_without_explicit_permission(
        self,
        mock_list_admin_users,
        mock_load_admin,
        client,
    ):
        admin = mock_admin(role_name="super_admin", permissions=[])
        mock_load_admin.return_value = admin
        mock_list_admin_users.return_value = list_response([admin_user_item(admin.id)])

        response = client.get("/v1/admin/admin-users", headers=auth_headers(admin))

        assert response.status_code == 200, response.json()
        assert response.json()["data"]["items"][0]["id"] == str(admin.id)


class TestAdminBusinessAPIs:
    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.users.service.AdminUserService.list_users")
    def test_user_list_api(self, mock_list_users, mock_load_admin, mock_get_permissions, client):
        admin = mock_admin(permissions=["users:view"])
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"users:view"}
        mock_list_users.return_value = list_response([user_list_item()])

        response = client.get("/v1/admin/users?keyword=alice", headers=auth_headers(admin))

        assert response.status_code == 200, response.json()
        assert response.json()["data"]["items"][0]["email"] == "alice@example.com"
        assert mock_list_users.call_args.args[0].keyword == "alice"

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.users.service.AdminUserService.ban_user")
    def test_user_ban_api(self, mock_ban_user, mock_load_admin, mock_get_permissions, client):
        admin = mock_admin(permissions=["users:ban"])
        user_id = uuid.uuid4()
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"users:ban"}
        mock_ban_user.return_value = MagicMock(model_dump=lambda: ban_payload(user_id, admin.id))

        response = client.post(
            f"/v1/admin/users/{user_id}/ban",
            headers=auth_headers(admin),
            json={"reason": "spam"},
        )

        assert response.status_code == 200, response.json()
        assert response.json()["data"]["is_banned"] is True
        assert mock_ban_user.call_args.kwargs["admin"] == admin
        assert mock_ban_user.call_args.kwargs["reason"] == "spam"

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.users.service.AdminUserService.adjust_credits")
    def test_user_adjust_credits_api(self, mock_adjust_credits, mock_load_admin, mock_get_permissions, client):
        admin = mock_admin(permissions=["credits:adjust"])
        user_id = uuid.uuid4()
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"credits:adjust"}
        mock_adjust_credits.return_value = MagicMock(model_dump=lambda: transaction_item(user_id))

        response = client.post(
            f"/v1/admin/users/{user_id}/adjust-credits",
            headers=auth_headers(admin),
            json={"amount": 50, "reason": "manual grant", "idempotency_key": "adjust-test-key"},
        )

        assert response.status_code == 200, response.json()
        assert response.json()["data"]["balance"] == 150
        assert mock_adjust_credits.call_args.kwargs["amount"] == 50
        assert mock_adjust_credits.call_args.kwargs["reason"] == "manual grant"

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.jobs.service.AdminJobService.list_jobs")
    def test_job_list_api(self, mock_list_jobs, mock_load_admin, mock_get_permissions, client):
        admin = mock_admin(permissions=["jobs:view"])
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"jobs:view"}
        mock_list_jobs.return_value = list_response([job_list_item()])

        response = client.get("/v1/admin/jobs?status=succeeded", headers=auth_headers(admin))

        assert response.status_code == 200, response.json()
        assert response.json()["data"]["items"][0]["status"] == "succeeded"
        assert mock_list_jobs.call_args.args[0].status == "succeeded"

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.products.service.AdminProductService.create_product")
    def test_product_create_api(self, mock_create_product, mock_load_admin, mock_get_permissions, client):
        admin = mock_admin(permissions=["products:create"])
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"products:create"}
        mock_create_product.return_value = MagicMock(
            model_dump=lambda: {"product": product_payload(active=True)},
        )

        response = client.post(
            "/v1/admin/products",
            headers=auth_headers(admin),
            json={
                "platform": "android",
                "product_id": "credits_100",
                "name": "100 credits",
                "product_type": "credit_pack",
                "credits": 100,
                "monthly_quota": 0,
                "price_cents": 999,
                "currency": "USD",
                "active": True,
            },
        )

        assert response.status_code == 200, response.json()
        assert response.json()["data"]["product"]["active"] is True
        assert mock_create_product.call_args.kwargs["admin"] == admin

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.products.service.AdminProductService.disable_product")
    def test_product_disable_api(self, mock_disable_product, mock_load_admin, mock_get_permissions, client):
        admin = mock_admin(permissions=["products:disable"])
        product_id = uuid.uuid4()
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"products:disable"}
        mock_disable_product.return_value = MagicMock(
            model_dump=lambda: {"product": product_payload(product_id, active=False)},
        )

        response = client.post(f"/v1/admin/products/{product_id}/disable", headers=auth_headers(admin))

        assert response.status_code == 200, response.json()
        assert response.json()["data"]["product"]["active"] is False
        assert mock_disable_product.call_args.kwargs["product_id"] == product_id


class TestAdminAuditAndIdempotency:
    def test_edit_image_detail_groups_brush_mask_assets_and_metadata(self):
        session = AsyncMock()
        service = AdminJobService(session)
        user_id = uuid.uuid4()
        job = mock_job(user_id=user_id, job_type="edit_image", status="succeeded")
        job.openai_request_id = "req-edit"
        job.openai_usage = {"prompt_tokens": 12}
        job.extra_metadata = {
            "edit_mode": "brush_mask",
            "image_asset_id": "image-asset",
            "mask_asset_id": "mask-asset",
        }
        job.events = []
        job.user = SimpleNamespace(
            id=user_id,
            email="alice@example.com",
            nickname="Alice",
            avatar_url=None,
        )

        def job_asset(role: str, sort_order: int):
            asset_id = uuid.uuid4()
            asset = SimpleNamespace(
                id=asset_id,
                type="result" if role == "output_image" else "original",
                public_url=f"https://cdn.test/{role}.png",
                width=64,
                height=64,
                mime_type="image/png",
                file_size=1024,
                created_at=datetime.now(timezone.utc),
            )
            return SimpleNamespace(
                role=role,
                sort_order=sort_order,
                asset_id=asset_id,
                asset=asset,
            )

        job.job_assets = [
            job_asset("input_image", 0),
            job_asset("input_mask", 1),
            job_asset("output_image", 2),
        ]

        response = service._detail_payload(job)

        assert response.job.type == "edit_image"
        assert response.job.metadata["edit_mode"] == "brush_mask"
        assert response.input_assets[0].role == "input_image"
        assert response.mask_asset is not None
        assert response.mask_asset.role == "input_mask"
        assert response.output_assets[0].role == "output_image"

    async def test_job_refund_is_idempotent(self):
        session = AsyncMock()
        admin = mock_admin(permissions=["jobs:refund"])
        job = mock_job(status="succeeded", credits_used=2, sub_quota=1)
        job.extra_metadata = None
        job.finished_at = datetime.now(timezone.utc)
        job.openai_request_id = None
        job.openai_usage = None
        service = AdminJobService(session)
        service._get_job_or_404 = AsyncMock(return_value=job)
        service._log_event = AsyncMock()
        session.refresh = AsyncMock()

        with (
            patch("app.modules.admin.jobs.service.BillingService.refund_for_failed_job", new_callable=AsyncMock) as mock_refund,
            patch("app.modules.admin.jobs.service.AdminAuditService.log_action", new_callable=AsyncMock),
        ):
            mock_refund.return_value = EntitlementResult(
                total_cost=0,
                used_subscription=True,
                subscription_quota_used=1,
                credits_used=2,
            )
            first = await service.refund_job(job_id=job.id, admin=admin, request=None)
            second = await service.refund_job(job_id=job.id, admin=admin, request=None)

        assert first.refunded is True
        assert first.refund == {
            "refunded": True,
            "subscription_quota_restored": 1,
            "credits_refunded": 2,
        }
        assert second.refunded is False
        assert second.refund == {"refunded": False, "already_refunded": True}
        mock_refund.assert_awaited_once()
        assert job.status == "refunded"
        assert job.extra_metadata["refunded"] is True

    async def test_user_ban_writes_audit_log(self):
        from app.modules.admin.users.service import AdminUserService

        session = AsyncMock()
        session.add = MagicMock()
        admin = mock_admin(permissions=["users:ban"])
        user_id = uuid.uuid4()
        service = AdminUserService(session)
        service._get_user_or_404 = AsyncMock(return_value=SimpleNamespace(id=user_id))
        service.get_active_ban = AsyncMock(return_value=None)

        async def flush_ban_defaults():
            ban = session.add.call_args.args[0]
            ban.id = uuid.uuid4()
            ban.created_at = datetime.now(timezone.utc)

        session.flush = AsyncMock(side_effect=flush_ban_defaults)
        session.refresh = AsyncMock()

        with patch("app.modules.admin.users.service.AdminAuditService.log_action", new_callable=AsyncMock) as mock_log:
            await service.ban_user(user_id=user_id, admin=admin, reason="spam", banned_until=None, request=None)

        mock_log.assert_awaited_once()
        assert mock_log.call_args.kwargs["action"] == "user.ban"
        assert mock_log.call_args.kwargs["target_id"] == user_id
        assert mock_log.call_args.kwargs["metadata"] == {"reason": "spam"}

    async def test_adjust_credits_writes_audit_log(self):
        from app.modules.admin.users.service import AdminUserService

        session = AsyncMock()
        session.add = MagicMock()
        admin = mock_admin(permissions=["credits:adjust"])
        user_id = uuid.uuid4()
        wallet = SimpleNamespace(id=uuid.uuid4(), balance=100)
        service = AdminUserService(session)
        service._get_user_or_404 = AsyncMock(return_value=SimpleNamespace(id=user_id))
        service._get_admin_adjust_transaction = AsyncMock(return_value=None)
        service._get_or_create_wallet_for_update = AsyncMock(return_value=wallet)

        async def flush_transaction_defaults():
            transaction = session.add.call_args.args[0]
            transaction.id = uuid.uuid4()
            transaction.created_at = datetime.now(timezone.utc)

        session.flush = AsyncMock(side_effect=flush_transaction_defaults)
        session.refresh = AsyncMock()

        with patch("app.modules.admin.users.service.AdminAuditService.log_action", new_callable=AsyncMock) as mock_log:
            response = await service.adjust_credits(
                user_id=user_id,
                admin=admin,
                amount=50,
                reason="manual grant",
                idempotency_key="adjust-service-key",
                request=None,
            )

        assert response.balance == 150
        mock_log.assert_awaited_once()
        assert mock_log.call_args.kwargs["action"] == "credits.adjust"
        assert mock_log.call_args.kwargs["before_data"] == {"credit_balance": 100}
        assert mock_log.call_args.kwargs["after_data"]["credit_balance"] == 150

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.audit.service.AdminAuditService.list_logs")
    def test_audit_log_list_api(self, mock_list_logs, mock_load_admin, mock_get_permissions, client):
        admin = mock_admin(permissions=["audit_logs:view"])
        log_id = uuid.uuid4()
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"audit_logs:view"}
        mock_list_logs.return_value = list_response(
            [
                {
                    "id": str(log_id),
                    "admin_user_id": str(admin.id),
                    "action": "user.ban",
                    "target_type": "user",
                    "target_id": str(uuid.uuid4()),
                    "ip_address": None,
                    "user_agent": None,
                    "before_data": None,
                    "after_data": {"is_banned": True},
                    "metadata": {"reason": "spam"},
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
            ],
        )

        response = client.get("/v1/admin/audit-logs?action=user.ban", headers=auth_headers(admin))

        assert response.status_code == 200, response.json()
        assert response.json()["data"]["items"][0]["action"] == "user.ban"
        assert mock_list_logs.call_args.args[0].action == "user.ban"


class TestAdminTestDatabaseIsolation:
    def test_backend_tests_use_test_database_url(self):
        settings = get_settings()

        assert settings.app_env == "testing"
        assert "image_app_test" in settings.database_url
        assert not settings.database_url.rstrip("/").endswith("/image_app")


class TestAdminSuperAdminCoverage:
    @patch("app.modules.admin.dependencies._load_admin")
    def test_super_admin_can_access_prompt_22_core_interfaces(self, mock_load_admin, client):
        admin = mock_admin(role_name="super_admin", permissions=[])
        product_id = uuid.uuid4()
        user_id = uuid.uuid4()
        job_id = uuid.uuid4()
        role_id = uuid.uuid4()
        mock_load_admin.return_value = admin

        role_item = {
            "id": str(role_id),
            "name": "operator",
            "description": None,
            "permission_codes": ["users:view"],
            "user_count": 0,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        permission_modules = {
            "modules": [
                {
                    "module": "users",
                    "permissions": [
                        {
                            "id": str(uuid.uuid4()),
                            "code": "users:view",
                            "name": "View users",
                            "module": "users",
                            "description": None,
                        }
                    ],
                }
            ]
        }
        job_action = {
            "job": {
                "id": str(job_id),
                "user_id": str(user_id),
                "type": "text_to_image",
                "status": "refunded",
                "prompt": "a cat",
                "negative_prompt": None,
                "model_name": "imagen-3",
                "aspect_ratio": "1:1",
                "image_size": "1024x1024",
                "quality": "high",
                "output_format": "png",
                "result_count": 1,
                "credits_cost": 2,
                "subscription_quota_used": 0,
                "credits_used": 2,
                "error_code": None,
                "error_message": None,
                "openai_request_id": None,
                "openai_usage": None,
                "metadata": {"refunded": True},
                "queued_at": None,
                "started_at": None,
                "finished_at": datetime.now(timezone.utc).isoformat(),
                "created_at": datetime.now(timezone.utc).isoformat(),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            },
            "new_job": None,
            "refunded": True,
            "refund": {"refunded": True, "credits_refunded": 2, "subscription_quota_restored": 0},
        }

        with (
            patch("app.modules.admin.admin_users.service.AdminAccountService.list_admin_users") as mock_admin_users,
            patch("app.modules.admin.users.service.AdminUserService.list_users") as mock_users,
            patch("app.modules.admin.users.service.AdminUserService.ban_user") as mock_ban,
            patch("app.modules.admin.users.service.AdminUserService.adjust_credits") as mock_adjust,
            patch("app.modules.admin.jobs.service.AdminJobService.list_jobs") as mock_jobs,
            patch("app.modules.admin.jobs.service.AdminJobService.refund_job") as mock_refund,
            patch("app.modules.admin.products.service.AdminProductService.create_product") as mock_create_product,
            patch("app.modules.admin.products.service.AdminProductService.disable_product") as mock_disable_product,
            patch("app.modules.admin.audit.service.AdminAuditService.list_logs") as mock_audit_logs,
            patch("app.modules.admin.roles.service.AdminRoleService.list_roles") as mock_roles,
            patch("app.modules.admin.roles.service.AdminRoleService.list_permissions") as mock_permissions,
        ):
            mock_admin_users.return_value = list_response([admin_user_item(admin.id)])
            mock_users.return_value = list_response([user_list_item(user_id)])
            mock_ban.return_value = MagicMock(model_dump=lambda: ban_payload(user_id, admin.id))
            mock_adjust.return_value = MagicMock(model_dump=lambda: transaction_item(user_id))
            mock_jobs.return_value = list_response([job_list_item(job_id, user_id)])
            mock_refund.return_value = MagicMock(model_dump=lambda: job_action)
            mock_create_product.return_value = MagicMock(model_dump=lambda: {"product": product_payload(product_id, active=True)})
            mock_disable_product.return_value = MagicMock(model_dump=lambda: {"product": product_payload(product_id, active=False)})
            mock_audit_logs.return_value = list_response([])
            mock_roles.return_value = MagicMock(model_dump=lambda: {"items": [role_item]})
            mock_permissions.return_value = MagicMock(model_dump=lambda: permission_modules)

            headers = auth_headers(admin)
            requests = [
                ("GET", "/v1/admin/admin-users", None),
                ("GET", "/v1/admin/users", None),
                ("POST", f"/v1/admin/users/{user_id}/ban", {"reason": "spam"}),
                ("POST", f"/v1/admin/users/{user_id}/adjust-credits", {"amount": 50, "reason": "manual grant", "idempotency_key": "adjust-coverage-key"}),
                ("GET", "/v1/admin/jobs", None),
                ("POST", f"/v1/admin/jobs/{job_id}/refund", None),
                (
                    "POST",
                    "/v1/admin/products",
                    {
                        "platform": "android",
                        "product_id": "credits_100",
                        "name": "100 credits",
                        "product_type": "credit_pack",
                        "credits": 100,
                        "monthly_quota": 0,
                        "price_cents": 999,
                        "currency": "USD",
                        "active": True,
                    },
                ),
                ("POST", f"/v1/admin/products/{product_id}/disable", None),
                ("GET", "/v1/admin/audit-logs", None),
                ("GET", "/v1/admin/roles", None),
                ("GET", "/v1/admin/permissions", None),
            ]

            for method, url, payload in requests:
                response = client.request(method, url, headers=headers, json=payload)
                assert response.status_code == 200, (method, url, response.json())


class TestAdminConfigSecurity:
    async def test_sensitive_config_key_is_rejected(self):
        from app.modules.admin.configs.schemas import AdminConfigUpdateRequest
        from app.modules.admin.configs.service import AdminConfigService

        service = AdminConfigService(AsyncMock())

        with pytest.raises(Exception) as exc_info:
            await service.upsert_config(
                key="openai_api_key",
                data=AdminConfigUpdateRequest(value="sk-test", description=None),
                admin=mock_admin(role_name="super_admin"),
                request=None,
            )

        assert getattr(exc_info.value, "code", "") == "CONFIG_SENSITIVE_VALUE_NOT_ALLOWED"

    async def test_zpay_config_must_use_secure_endpoint(self):
        from app.modules.admin.configs.schemas import AdminConfigUpdateRequest
        from app.modules.admin.configs.service import AdminConfigService

        service = AdminConfigService(AsyncMock())

        with pytest.raises(Exception) as exc_info:
            await service.upsert_config(
                key="zpay",
                data=AdminConfigUpdateRequest(
                    value={"enabled": True, "key_ciphertext": "unsafe"},
                    description=None,
                ),
                admin=mock_admin(role_name="super_admin"),
                request=None,
            )

        assert getattr(exc_info.value, "code", "") == "CONFIG_SENSITIVE_VALUE_NOT_ALLOWED"

    def test_sensitive_config_payload_is_redacted(self):
        from app.modules.admin.configs.service import AdminConfigService

        config = SimpleNamespace(
            config_key="runtime_config",
            config_value={"nested": {"r2_secret_access_key": "secret-value"}, "safe": "ok"},
            description=None,
            updated_by=None,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        payload = AdminConfigService._config_payload(config)

        assert payload.value["safe"] == "ok"
        assert payload.value["nested"]["r2_secret_access_key"] == "***REDACTED***"


class TestAdminRolesAndPermissions:
    async def test_update_role_permissions_writes_audit_log(self):
        session = AsyncMock()
        session.add = MagicMock()
        admin = mock_admin(role_name="super_admin")
        role_id = uuid.uuid4()
        view_permission = SimpleNamespace(id=uuid.uuid4(), code="users:view", name="View users", module="users", description=None)
        ban_permission = SimpleNamespace(id=uuid.uuid4(), code="users:ban", name="Ban users", module="users", description=None)
        before_role = self._role(role_id, [view_permission])
        after_role = self._role(role_id, [view_permission, ban_permission])
        permission_result = MagicMock()
        permission_result.scalars.return_value.all.return_value = [view_permission, ban_permission]
        session.execute.side_effect = [permission_result, MagicMock()]
        service = AdminRoleService(session)
        service._get_role_or_404 = AsyncMock(side_effect=[before_role, after_role])

        with patch("app.modules.admin.roles.service.AdminAuditService.log_action", new_callable=AsyncMock) as mock_log:
            response = await service.update_role_permissions(
                role_id=role_id,
                data=RolePermissionsUpdateRequest(permission_codes=["users:view", "users:ban", "users:view"]),
                admin=admin,
                request=None,
            )

        assert response.role.permission_codes == ["users:ban", "users:view"]
        mock_log.assert_awaited_once()
        assert mock_log.call_args.kwargs["action"] == "role.permissions.update"
        assert mock_log.call_args.kwargs["target_id"] == role_id
        assert mock_log.call_args.kwargs["before_data"]["role"]["permission_codes"] == ["users:view"]
        assert mock_log.call_args.kwargs["after_data"]["role"]["permission_codes"] == ["users:ban", "users:view"]

    async def test_permissions_are_grouped_by_module(self):
        session = AsyncMock()
        permissions = [
            SimpleNamespace(id=uuid.uuid4(), code="roles:manage", name="Manage roles", module="roles", description=None),
            SimpleNamespace(id=uuid.uuid4(), code="users:ban", name="Ban users", module="users", description=None),
            SimpleNamespace(id=uuid.uuid4(), code="users:view", name="View users", module="users", description=None),
        ]
        result = MagicMock()
        result.scalars.return_value.all.return_value = permissions
        session.execute.return_value = result

        response = await AdminRoleService(session).list_permissions()

        assert [module.module for module in response.modules] == ["roles", "users"]
        assert [permission.code for permission in response.modules[1].permissions] == ["users:ban", "users:view"]

    @staticmethod
    def _role(role_id: uuid.UUID, permissions: list[AdminPermission]) -> AdminRole:
        role = MagicMock(spec=AdminRole)
        role.id = role_id
        role.name = "operator"
        role.description = None
        role.created_at = datetime.now(timezone.utc)
        role.users = []
        role.role_permissions = []
        for permission in permissions:
            role_permission = MagicMock(spec=AdminRolePermission)
            role_permission.permission = permission
            role.role_permissions.append(role_permission)
        return role
