import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from pydantic import ValidationError

from app.core.exceptions import AppException
from app.modules.admin.auth.service import create_admin_jwt
from app.modules.admin.models import AdminUser
from app.modules.admin.style_presets.schemas import AdminStylePresetCreateRequest
from app.modules.admin.style_presets.service import (
    STYLE_PRESET_DUPLICATE,
    AdminStylePresetService,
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
    admin.role.name = "operator"
    admin.role.role_permissions = permission_items
    return admin


def mock_style_preset(**kwargs):
    preset = MagicMock()
    preset.id = kwargs.get("id", uuid.uuid4())
    preset.key = kwargs.get("key", "photorealistic")
    preset.name = kwargs.get("name", "Photorealistic")
    preset.description = kwargs.get("description", "photo style")
    preset.prompt_suffix = kwargs.get("prompt_suffix", "highly detailed")
    preset.negative_prompt = kwargs.get("negative_prompt", "blurry")
    preset.cover_url = kwargs.get("cover_url", "https://cdn.example.com/style.png")
    preset.sort_order = kwargs.get("sort_order", 10)
    preset.enabled = kwargs.get("enabled", True)
    preset.created_at = kwargs.get("created_at", datetime.now(timezone.utc))
    preset.updated_at = kwargs.get("updated_at", datetime.now(timezone.utc))
    return preset


class TestAdminStylePresetsAPI:
    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.style_presets.service.AdminStylePresetService.list_style_presets")
    def test_list_style_presets_uses_view_permission_and_filters(
        self,
        mock_list_style_presets,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["style_presets:view"])
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"style_presets:view"}
        mock_list_style_presets.return_value = MagicMock(
            model_dump=lambda: {
                "items": [],
                "pagination": {"page": 1, "page_size": 20, "total": 0, "total_pages": 0},
            }
        )
        token = create_admin_jwt(admin)

        response = client.get(
            "/v1/admin/style-presets?enabled=true&keyword=photo",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200, response.json()
        filters = mock_list_style_presets.call_args.args[0]
        assert filters.enabled is True
        assert filters.keyword == "photo"

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.style_presets.service.AdminStylePresetService.create_style_preset")
    def test_create_style_preset_uses_create_permission(
        self,
        mock_create_style_preset,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["style_presets:create"])
        preset_id = uuid.uuid4()
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"style_presets:create"}
        mock_create_style_preset.return_value = MagicMock(
            model_dump=lambda: {
                "style_preset": {
                    "id": str(preset_id),
                    "key": "photo_style",
                    "name": "Photo Style",
                    "description": None,
                    "prompt_suffix": "highly detailed",
                    "negative_prompt": None,
                    "cover_url": None,
                    "sort_order": 1,
                    "enabled": True,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
            }
        )
        token = create_admin_jwt(admin)

        response = client.post(
            "/v1/admin/style-presets",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "key": "photo_style",
                "name": "Photo Style",
                "prompt_suffix": "highly detailed",
                "sort_order": 1,
                "enabled": True,
            },
        )

        assert response.status_code == 200, response.json()
        assert mock_create_style_preset.call_args.kwargs["admin"] == admin

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.style_presets.service.AdminStylePresetService.delete_style_preset")
    def test_delete_style_preset_uses_delete_permission(
        self,
        mock_delete_style_preset,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["style_presets:delete"])
        preset_id = uuid.uuid4()
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"style_presets:delete"}
        mock_delete_style_preset.return_value = MagicMock(
            model_dump=lambda: {
                "style_preset": {
                    "id": str(preset_id),
                    "key": "photo_style",
                    "name": "Photo Style",
                    "description": None,
                    "prompt_suffix": None,
                    "negative_prompt": None,
                    "cover_url": None,
                    "sort_order": 1,
                    "enabled": False,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
            }
        )
        token = create_admin_jwt(admin)

        response = client.delete(
            f"/v1/admin/style-presets/{preset_id}",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200, response.json()
        assert mock_delete_style_preset.call_args.kwargs["preset_id"] == preset_id


class TestAdminStylePresetService:
    async def test_create_style_preset_rejects_duplicate_key(self):
        session = AsyncMock()
        duplicate = mock_style_preset()
        session.execute.return_value = MagicMock(scalar_one_or_none=lambda: duplicate)
        service = AdminStylePresetService(session)
        admin = mock_admin()
        data = AdminStylePresetCreateRequest(key="photo_style", name="Photo Style")

        try:
            await service.create_style_preset(data=data, admin=admin, request=None)
            assert False, "expected duplicate key error"
        except AppException as exc:
            assert exc.code == STYLE_PRESET_DUPLICATE
            assert exc.status_code == 409

    async def test_delete_style_preset_disables_and_writes_audit(self):
        session = AsyncMock()
        preset = mock_style_preset(enabled=True)
        service = AdminStylePresetService(session)
        service._get_preset_or_404 = AsyncMock(return_value=preset)
        admin = mock_admin()

        with patch("app.modules.admin.style_presets.service.AdminAuditService.log_action", new_callable=AsyncMock) as mock_log:
            response = await service.delete_style_preset(preset_id=preset.id, admin=admin, request=None)

        assert preset.enabled is False
        assert response.style_preset.enabled is False
        mock_log.assert_awaited_once()
        assert mock_log.call_args.kwargs["action"] == "style_preset.delete"
        assert mock_log.call_args.kwargs["metadata"] == {"delete_strategy": "disable"}

    def test_create_request_rejects_invalid_key(self):
        try:
            AdminStylePresetCreateRequest(key="Photo-Style", name="Photo Style")
            assert False, "expected key validation error"
        except ValidationError as exc:
            assert "String should match pattern" in str(exc)