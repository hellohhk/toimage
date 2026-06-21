import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from app.core.exceptions import AppException
from app.modules.admin.auth.service import create_admin_jwt
from app.modules.admin.models import AdminUser
from app.modules.admin.products.schemas import AdminProductCreateRequest, AdminProductUpdateRequest
from app.modules.admin.products.service import (
    PRODUCT_DUPLICATE,
    PRODUCT_IN_USE,
    PRODUCT_INVALID_GRANT,
    AdminProductService,
)


def mock_admin(admin_id: uuid.UUID | None = None, permissions: list[str] | None = None) -> AdminUser:
    admin = MagicMock(spec=AdminUser)
    admin.id = admin_id or uuid.uuid4()
    admin.email = "admin@example.com"
    admin.role_id = uuid.uuid4()
    admin.status = "active"
    permission_items = []
    for code in permissions or []:
        permission = MagicMock()
        permission.code = code
        role_permission = MagicMock()
        role_permission.permission = permission
        permission_items.append(role_permission)
    admin.role = MagicMock()
    admin.role.name = "product_manager"
    admin.role.role_permissions = permission_items
    return admin


def mock_product(**kwargs):
    product = MagicMock()
    product.id = kwargs.get("id", uuid.uuid4())
    product.platform = kwargs.get("platform", "android")
    product.product_id = kwargs.get("product_id", "credits_100")
    product.name = kwargs.get("name", "100 credits")
    product.product_type = kwargs.get("product_type", "credit_pack")
    product.credits = kwargs.get("credits", 100)
    product.monthly_quota = kwargs.get("monthly_quota", 0)
    product.price_cents = kwargs.get("price_cents", 999)
    product.currency = kwargs.get("currency", "USD")
    product.active = kwargs.get("active", True)
    product.created_at = kwargs.get("created_at", datetime.now(timezone.utc))
    return product


class TestAdminProductsAPI:
    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.products.service.AdminProductService.list_products")
    def test_list_products_uses_view_permission_and_filters(
        self,
        mock_list_products,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["products:view"])
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"products:view"}
        mock_list_products.return_value = MagicMock(
            model_dump=lambda: {
                "items": [],
                "pagination": {"page": 1, "page_size": 20, "total": 0, "total_pages": 0},
            }
        )
        token = create_admin_jwt(admin)

        response = client.get(
            "/v1/admin/products?platform=wechat&product_type=subscription&active=true",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200, response.json()
        filters = mock_list_products.call_args.args[0]
        assert filters.platform == "wechat"
        assert filters.product_type == "subscription"
        assert filters.active is True

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.products.service.AdminProductService.create_product")
    def test_create_product_uses_create_permission(
        self,
        mock_create_product,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["products:create"])
        product_id = uuid.uuid4()
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"products:create"}
        mock_create_product.return_value = MagicMock(
            model_dump=lambda: {
                "product": {
                    "id": str(product_id),
                    "platform": "android",
                    "product_id": "credits_100",
                    "name": "100 credits",
                    "product_type": "credit_pack",
                    "credits": 100,
                    "monthly_quota": 0,
                    "price_cents": 999,
                    "currency": "USD",
                    "active": True,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
            }
        )
        token = create_admin_jwt(admin)

        response = client.post(
            "/v1/admin/products",
            headers={"Authorization": f"Bearer {token}"},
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
        assert mock_create_product.call_args.kwargs["admin"] == admin

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.products.service.AdminProductService.disable_product")
    def test_disable_product_uses_disable_permission(
        self,
        mock_disable_product,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["products:disable"])
        product_id = uuid.uuid4()
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"products:disable"}
        mock_disable_product.return_value = MagicMock(
            model_dump=lambda: {
                "product": {
                    "id": str(product_id),
                    "platform": "android",
                    "product_id": "credits_100",
                    "name": "100 credits",
                    "product_type": "credit_pack",
                    "credits": 100,
                    "monthly_quota": 0,
                    "price_cents": 999,
                    "currency": "USD",
                    "active": False,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
            }
        )
        token = create_admin_jwt(admin)

        response = client.post(
            f"/v1/admin/products/{product_id}/disable",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200, response.json()
        assert mock_disable_product.call_args.kwargs["product_id"] == product_id

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.products.service.AdminProductService.delete_product")
    def test_delete_product_uses_delete_permission(
        self,
        mock_delete_product,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["products:delete"])
        product_id = uuid.uuid4()
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"products:delete"}
        mock_delete_product.return_value = MagicMock(
            model_dump=lambda: {
                "product": {
                    "id": str(product_id),
                    "platform": "android",
                    "product_id": "credits_100",
                    "name": "100 credits",
                    "product_type": "credit_pack",
                    "credits": 100,
                    "monthly_quota": 0,
                    "price_cents": 999,
                    "currency": "USD",
                    "active": True,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
            }
        )
        token = create_admin_jwt(admin)

        response = client.delete(
            f"/v1/admin/products/{product_id}",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200, response.json()
        assert mock_delete_product.call_args.kwargs["product_id"] == product_id

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    def test_delete_product_without_permission_is_forbidden(
        self,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["products:update"])
        product_id = uuid.uuid4()
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"products:update"}
        token = create_admin_jwt(admin)

        response = client.delete(
            f"/v1/admin/products/{product_id}",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 403


class TestAdminProductService:
    async def test_create_product_rejects_duplicate_platform_product_id(self):
        session = AsyncMock()
        duplicate = mock_product()
        session.execute.return_value = MagicMock(scalar_one_or_none=lambda: duplicate)
        service = AdminProductService(session)
        admin = mock_admin()
        data = AdminProductCreateRequest(
            platform="android",
            product_id="credits_100",
            name="100 credits",
            product_type="credit_pack",
            credits=100,
            monthly_quota=0,
        )

        try:
            await service.create_product(data=data, admin=admin, request=None)
            assert False, "expected duplicate product error"
        except AppException as exc:
            assert exc.code == PRODUCT_DUPLICATE
            assert exc.status_code == 409

    async def test_update_product_rejects_invalid_subscription_quota(self):
        session = AsyncMock()
        product = mock_product(product_type="credit_pack", credits=100, monthly_quota=0)
        service = AdminProductService(session)
        service._get_product_or_404 = AsyncMock(return_value=product)
        admin = mock_admin()
        data = AdminProductUpdateRequest(product_type="subscription", monthly_quota=0)

        try:
            await service.update_product(product_id=product.id, data=data, admin=admin, request=None)
            assert False, "expected invalid grant error"
        except AppException as exc:
            assert exc.code == PRODUCT_INVALID_GRANT
            assert exc.status_code == 400

    async def test_disable_product_sets_active_false_and_writes_audit(self):
        session = AsyncMock()
        product = mock_product(active=True)
        service = AdminProductService(session)
        service._get_product_or_404 = AsyncMock(return_value=product)
        admin = mock_admin()

        with patch("app.modules.admin.products.service.AdminAuditService.log_action", new_callable=AsyncMock) as mock_log:
            response = await service.disable_product(product_id=product.id, admin=admin, request=None)

        assert product.active is False
        assert response.product.active is False
        mock_log.assert_awaited_once()
        assert mock_log.call_args.kwargs["action"] == "product.disable"

    async def test_delete_product_removes_unused_product_and_writes_audit(self):
        session = AsyncMock()
        session.execute.return_value = MagicMock(scalar_one_or_none=lambda: None)
        product = mock_product()
        service = AdminProductService(session)
        service._get_product_or_404 = AsyncMock(return_value=product)
        admin = mock_admin()

        with patch("app.modules.admin.products.service.AdminAuditService.log_action", new_callable=AsyncMock) as mock_log:
            response = await service.delete_product(product_id=product.id, admin=admin, request=None)

        session.delete.assert_awaited_once_with(product)
        session.flush.assert_awaited()
        assert response.product.id == str(product.id)
        mock_log.assert_awaited_once()
        assert mock_log.call_args.kwargs["action"] == "product.delete"

    async def test_delete_product_rejects_payment_history(self):
        session = AsyncMock()
        session.execute.return_value = MagicMock(scalar_one_or_none=lambda: uuid.uuid4())
        product = mock_product(platform="zpay", product_id="credit_100")
        service = AdminProductService(session)
        service._get_product_or_404 = AsyncMock(return_value=product)
        admin = mock_admin()

        try:
            await service.delete_product(product_id=product.id, admin=admin, request=None)
            assert False, "expected product in use error"
        except AppException as exc:
            assert exc.code == PRODUCT_IN_USE
            assert exc.status_code == 409
        session.delete.assert_not_called()

    async def test_delete_product_rejects_subscription_history(self):
        session = AsyncMock()
        session.execute.side_effect = [
            MagicMock(scalar_one_or_none=lambda: None),
            MagicMock(scalar_one_or_none=lambda: uuid.uuid4()),
        ]
        product = mock_product(platform="zpay", product_id="subscription_month")
        service = AdminProductService(session)
        service._get_product_or_404 = AsyncMock(return_value=product)
        admin = mock_admin()

        try:
            await service.delete_product(product_id=product.id, admin=admin, request=None)
            assert False, "expected product in use error"
        except AppException as exc:
            assert exc.code == PRODUCT_IN_USE
            assert exc.status_code == 409
        session.delete.assert_not_called()

    def test_create_request_requires_credit_pack_credits(self):
        try:
            AdminProductCreateRequest(
                platform="android",
                product_id="bad_credit_pack",
                name="bad",
                product_type="credit_pack",
                credits=0,
                monthly_quota=0,
            )
            assert False, "expected validation error"
        except ValueError as exc:
            assert "credits > 0" in str(exc)

    def test_create_request_requires_subscription_monthly_quota(self):
        try:
            AdminProductCreateRequest(
                platform="wechat",
                product_id="bad_subscription",
                name="bad",
                product_type="subscription",
                credits=0,
                monthly_quota=0,
            )
            assert False, "expected validation error"
        except ValueError as exc:
            assert "monthly_quota > 0" in str(exc)
