import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from tests.conftest import mock_asset, mock_job, mock_user
from app.modules.admin.assets.schemas import AdminAssetListFilter
from app.modules.admin.assets.service import AdminAssetService
from app.modules.admin.auth.service import create_admin_jwt
from app.modules.admin.models import AdminUser
from app.modules.jobs.models import JobAsset
from app.modules.jobs.router import _job_to_response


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
    admin.role.name = "asset_manager"
    admin.role.role_permissions = permission_items
    return admin


class TestAdminAssetsAPI:
    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.assets.service.AdminAssetService.list_assets")
    def test_list_assets_requires_view_permission(
        self,
        mock_list_assets,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["assets:view"])
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"assets:view"}
        mock_list_assets.return_value = MagicMock(
            model_dump=lambda: {
                "items": [
                    {
                        "id": str(uuid.uuid4()),
                        "user_id": str(uuid.uuid4()),
                        "user_email": "alice@example.com",
                        "type": "original",
                        "public_url": "https://cdn.example.com/a.png",
                        "width": 1024,
                        "height": 1024,
                        "mime_type": "image/png",
                        "file_size": 123,
                        "created_at": datetime.now(timezone.utc).isoformat(),
                    }
                ],
                "pagination": {"page": 1, "page_size": 20, "total": 1, "total_pages": 1},
            }
        )
        token = create_admin_jwt(admin)

        response = client.get(
            "/v1/admin/assets?type=original&page=1&page_size=20",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200, response.json()
        assert response.json()["data"]["items"][0]["type"] == "original"
        filters = mock_list_assets.call_args.args[0]
        assert filters.type == "original"

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    def test_list_assets_rejects_invalid_type(
        self,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["assets:view"])
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"assets:view"}
        token = create_admin_jwt(admin)

        response = client.get(
            "/v1/admin/assets?type=avatar",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 422

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.assets.service.AdminAssetService.delete_asset")
    def test_delete_asset_requires_delete_permission_and_reason(
        self,
        mock_delete_asset,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["assets:delete"])
        asset_id = uuid.uuid4()
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"assets:delete"}
        mock_delete_asset.return_value = MagicMock(
            model_dump=lambda: {
                "asset": {
                    "id": str(asset_id),
                    "user_id": str(uuid.uuid4()),
                    "type": "original",
                    "storage_bucket": "bucket",
                    "storage_key": "key.png",
                    "public_url": "https://cdn.example.com/key.png",
                    "preview_url": None,
                    "width": 1024,
                    "height": 1024,
                    "mime_type": "image/png",
                    "file_size": 123,
                    "checksum": None,
                    "deleted_at": datetime.now(timezone.utc).isoformat(),
                    "deleted_by": str(admin.id),
                    "delete_reason": "违规内容",
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
            }
        )
        token = create_admin_jwt(admin)

        response = client.request(
            "DELETE",
            f"/v1/admin/assets/{asset_id}",
            headers={"Authorization": f"Bearer {token}"},
            json={"reason": "违规内容"},
        )

        assert response.status_code == 200, response.json()
        assert response.json()["data"]["asset"]["deleted_by"] == str(admin.id)
        assert mock_delete_asset.call_args.kwargs["reason"] == "违规内容"


class TestAdminAssetService:
    async def test_delete_asset_soft_deletes_and_writes_audit_log(self):
        session = AsyncMock()
        asset = mock_asset(user_id=uuid.uuid4(), public_url="https://cdn.example.com/a.png")
        asset.deleted_at = None
        asset.deleted_by = None
        asset.delete_reason = None
        asset.user = mock_user(asset.user_id, email="alice@example.com")
        session.execute.side_effect = [
            MagicMock(scalar_one_or_none=lambda: asset),
        ]
        admin = mock_admin(permissions=["assets:delete"])

        with patch("app.modules.admin.assets.service.AdminAuditService.log_action", new_callable=AsyncMock) as mock_log:
            response = await AdminAssetService(session).delete_asset(
                asset_id=asset.id,
                admin=admin,
                reason="违规内容",
                request=None,
            )

        assert asset.deleted_at is not None
        assert asset.deleted_by == admin.id
        assert asset.delete_reason == "违规内容"
        assert response.asset.preview_url is None
        mock_log.assert_awaited_once()
        assert mock_log.call_args.kwargs["action"] == "asset.delete"
        assert mock_log.call_args.kwargs["target_id"] == asset.id

    async def test_list_assets_excludes_soft_deleted_assets(self):
        session = AsyncMock()
        count_result = MagicMock()
        count_result.scalar.return_value = 0
        rows_result = MagicMock()
        rows_result.all.return_value = []
        session.execute.side_effect = [count_result, rows_result]

        response = await AdminAssetService(session).list_assets(
            AdminAssetListFilter(page=1, page_size=20),
        )

        assert response.items == []
        assert response.pagination.total == 0
        executed_sql = [str(call.args[0]) for call in session.execute.call_args_list]
        assert all("deleted_at IS NULL" in statement for statement in executed_sql)


class TestDeletedAssetUserHistory:
    def test_job_history_asset_placeholder_hides_deleted_public_url(self, user_a_id):
        asset = mock_asset(user_id=user_a_id, public_url="https://cdn.example.com/deleted.png")
        asset.deleted_at = datetime.now(timezone.utc)
        job = mock_job(user_id=user_a_id, status="succeeded")
        job_asset = MagicMock(spec=JobAsset)
        job_asset.asset = asset
        job_asset.role = "output"
        job_asset.sort_order = 0
        job.job_assets = [job_asset]

        response = _job_to_response(job)

        assert response.output_assets[0].public_url is None
        assert response.output_assets[0].deleted is True
        assert response.output_assets[0].display_message == "资源已删除"
        assert response.result_asset_ids == [asset.id]