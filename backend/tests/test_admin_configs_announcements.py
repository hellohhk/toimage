import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.modules.admin.announcements.service import AdminAnnouncementService
from app.modules.admin.auth.service import create_admin_jwt
from app.modules.admin.configs.encryption import decrypt_config_value, encrypt_config_value
from app.modules.admin.configs.schemas import (
    AccountCreationConfigUpdateRequest,
    AdminConfigUpdateRequest,
    OldPhotoRestoreConfigUpdateRequest,
)
from app.modules.admin.configs.secure_schemas import (
    ImageModelSecureConfigUpdateRequest,
    SmtpInternalConfig,
    SmtpSecureConfigUpdateRequest,
)
from app.modules.admin.configs.secure_service import AdminSecureConfigService
from app.modules.admin.configs.service import AdminConfigService
from app.modules.admin.models import AdminUser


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


def mock_config(**kwargs):
    config = MagicMock()
    config.id = kwargs.get("id", uuid.uuid4())
    config.config_key = kwargs.get("config_key", "maintenance_mode")
    config.config_value = kwargs.get("config_value", False)
    config.description = kwargs.get("description", "maintenance switch")
    config.updated_by = kwargs.get("updated_by")
    config.created_at = kwargs.get("created_at", datetime.now(timezone.utc))
    config.updated_at = kwargs.get("updated_at", datetime.now(timezone.utc))
    return config


def mock_announcement(**kwargs):
    announcement = MagicMock()
    announcement.id = kwargs.get("id", uuid.uuid4())
    announcement.title = kwargs.get("title", "Maintenance")
    announcement.content = kwargs.get("content", "We will maintain the service")
    announcement.platform = kwargs.get("platform", "all")
    announcement.enabled = kwargs.get("enabled", True)
    announcement.display_type = kwargs.get("display_type", "silent")
    announcement.status = kwargs.get("status", "published" if announcement.enabled else "draft")
    announcement.priority = kwargs.get("priority", 0)
    announcement.cover_url = kwargs.get("cover_url")
    announcement.start_at = kwargs.get("start_at")
    announcement.end_at = kwargs.get("end_at")
    announcement.published_at = kwargs.get("published_at")
    announcement.archived_at = kwargs.get("archived_at")
    announcement.created_by = kwargs.get("created_by")
    announcement.created_at = kwargs.get("created_at", datetime.now(timezone.utc))
    announcement.updated_at = kwargs.get("updated_at", datetime.now(timezone.utc))
    return announcement


class TestAdminConfigsAPI:
    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.configs.service.AdminConfigService.list_configs")
    def test_list_configs_uses_view_permission_and_filters(
        self,
        mock_list_configs,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["configs:view"])
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"configs:view"}
        mock_list_configs.return_value = MagicMock(
            model_dump=lambda: {
                "items": [],
                "pagination": {"page": 1, "page_size": 50, "total": 0, "total_pages": 0},
            }
        )
        token = create_admin_jwt(admin)

        response = client.get(
            "/v1/admin/configs?keyword=upload&page=1&page_size=50",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200, response.json()
        filters = mock_list_configs.call_args.args[0]
        assert filters.keyword == "upload"
        assert filters.page_size == 50

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.configs.service.AdminConfigService.upsert_config")
    def test_update_config_accepts_json_value_and_uses_update_permission(
        self,
        mock_upsert_config,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["configs:update"])
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"configs:update"}
        mock_upsert_config.return_value = MagicMock(
            model_dump=lambda: {
                "config": {
                    "key": "maintenance_mode",
                    "value": {"enabled": True, "message": "upgrading"},
                    "description": "maintenance switch",
                    "updated_by": str(admin.id),
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
            }
        )
        token = create_admin_jwt(admin)

        response = client.put(
            "/v1/admin/configs/maintenance_mode",
            headers={"Authorization": f"Bearer {token}"},
            json={"value": {"enabled": True, "message": "upgrading"}, "description": "maintenance switch"},
        )

        assert response.status_code == 200, response.json()
        assert mock_upsert_config.call_args.kwargs["key"] == "maintenance_mode"
        assert mock_upsert_config.call_args.kwargs["admin"] == admin

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.configs.secure_service.AdminSecureConfigService.get_smtp")
    def test_get_smtp_config_uses_target_route(
        self,
        mock_get_smtp,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["configs:view"])
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"configs:view"}
        mock_get_smtp.return_value = MagicMock(model_dump=lambda: {"enabled": False, "password_configured": False})
        token = create_admin_jwt(admin)

        response = client.get(
            "/v1/admin/configs/smtp",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200, response.json()
        mock_get_smtp.assert_awaited_once()

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.configs.secure_service.AdminSecureConfigService.update_image_model")
    def test_update_image_model_config_uses_target_route(
        self,
        mock_update_image_model,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["configs:update"])
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"configs:update"}
        mock_update_image_model.return_value = MagicMock(model_dump=lambda: {"enabled": True, "api_key_configured": True})
        token = create_admin_jwt(admin)

        response = client.put(
            "/v1/admin/configs/image-model",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "enabled": True,
                "provider": "openai_compatible",
                "base_url": "https://api.openai.com/v1",
                "api_key": "sk-test-key",
                "model": "gpt-image-2",
                "timeout_seconds": 120,
            },
        )

        assert response.status_code == 200, response.json()
        mock_update_image_model.assert_awaited_once()

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.configs.secure_service.AdminSecureConfigService.get_zpay")
    def test_get_zpay_config_uses_target_route(
        self,
        mock_get_zpay,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["configs:view"])
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"configs:view"}
        mock_get_zpay.return_value = MagicMock(model_dump=lambda: {"enabled": False, "key_configured": False})
        token = create_admin_jwt(admin)

        response = client.get(
            "/v1/admin/configs/zpay",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200, response.json()
        assert "key" not in response.json()["data"]
        assert "key_ciphertext" not in response.json()["data"]
        mock_get_zpay.assert_awaited_once()

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.configs.service.AdminConfigService.get_account_creation_config")
    def test_get_account_creation_config_uses_target_route(
        self,
        mock_get_account_creation_config,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["configs:view"])
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"configs:view"}
        mock_get_account_creation_config.return_value = MagicMock(model_dump=lambda: {"initial_credits": 20})
        token = create_admin_jwt(admin)

        response = client.get(
            "/v1/admin/configs/account-creation",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200, response.json()
        assert response.json()["data"]["initial_credits"] == 20
        mock_get_account_creation_config.assert_awaited_once()

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.configs.service.AdminConfigService.update_account_creation_config")
    def test_update_account_creation_config_uses_target_route(
        self,
        mock_update_account_creation_config,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["configs:update"])
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"configs:update"}
        mock_update_account_creation_config.return_value = MagicMock(model_dump=lambda: {"initial_credits": 66})
        token = create_admin_jwt(admin)

        response = client.put(
            "/v1/admin/configs/account-creation",
            headers={"Authorization": f"Bearer {token}"},
            json={"initial_credits": 66},
        )

        assert response.status_code == 200, response.json()
        assert response.json()["data"]["initial_credits"] == 66
        mock_update_account_creation_config.assert_awaited_once()
        assert mock_update_account_creation_config.call_args.kwargs["data"].initial_credits == 66

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.configs.service.AdminConfigService.get_old_photo_restore_config")
    def test_get_old_photo_restore_config_uses_target_route(
        self,
        mock_get_old_photo_restore_config,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["configs:view"])
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"configs:view"}
        mock_get_old_photo_restore_config.return_value = MagicMock(
            model_dump=lambda: {
                "prompt": "custom restore prompt",
                "default_prompt": "default restore prompt",
                "is_default": False,
            }
        )
        token = create_admin_jwt(admin)

        response = client.get(
            "/v1/admin/configs/old-photo-restore",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200, response.json()
        assert response.json()["data"]["prompt"] == "custom restore prompt"
        mock_get_old_photo_restore_config.assert_awaited_once()

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.configs.service.AdminConfigService.update_old_photo_restore_config")
    def test_update_old_photo_restore_config_uses_target_route(
        self,
        mock_update_old_photo_restore_config,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["configs:update"])
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"configs:update"}
        mock_update_old_photo_restore_config.return_value = MagicMock(
            model_dump=lambda: {
                "prompt": "custom restore prompt",
                "default_prompt": "default restore prompt",
                "is_default": False,
            }
        )
        token = create_admin_jwt(admin)

        response = client.put(
            "/v1/admin/configs/old-photo-restore",
            headers={"Authorization": f"Bearer {token}"},
            json={"prompt": " custom restore prompt "},
        )

        assert response.status_code == 200, response.json()
        assert mock_update_old_photo_restore_config.call_args.kwargs["data"].prompt == "custom restore prompt"

    def test_user_token_cannot_access_zpay_admin_config(self, client, auth_a):
        response = client.get("/v1/admin/configs/zpay", headers=auth_a)

        assert response.status_code == 401
        assert response.json()["error"]["code"] == "ADMIN_UNAUTHORIZED"


class TestAdminAnnouncementsAPI:
    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.announcements.service.AdminAnnouncementService.list_announcements")
    def test_list_announcements_uses_view_permission_and_filters(
        self,
        mock_list_announcements,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["announcements:view"])
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"announcements:view"}
        mock_list_announcements.return_value = MagicMock(
            model_dump=lambda: {
                "items": [],
                "pagination": {"page": 1, "page_size": 20, "total": 0, "total_pages": 0},
            }
        )
        token = create_admin_jwt(admin)

        response = client.get(
            "/v1/admin/announcements?platform=wechat&enabled=true&keyword=upgrade",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200, response.json()
        filters = mock_list_announcements.call_args.args[0]
        assert filters.platform == "wechat"
        assert filters.enabled is True
        assert filters.keyword == "upgrade"

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.announcements.service.AdminAnnouncementService.delete_announcement")
    def test_delete_announcement_uses_delete_permission(
        self,
        mock_delete_announcement,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["announcements:delete"])
        announcement_id = uuid.uuid4()
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"announcements:delete"}
        mock_delete_announcement.return_value = MagicMock(
            model_dump=lambda: {
                "announcement": {
                    "id": str(announcement_id),
                    "title": "Maintenance",
                    "content": "We will maintain the service",
                    "platform": "all",
                    "enabled": False,
                    "display_type": "silent",
                    "status": "archived",
                    "priority": 0,
                    "cover_url": None,
                    "start_at": None,
                    "end_at": None,
                    "published_at": None,
                    "archived_at": datetime.now(timezone.utc).isoformat(),
                    "created_by": str(admin.id),
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
            }
        )
        token = create_admin_jwt(admin)

        response = client.delete(
            f"/v1/admin/announcements/{announcement_id}",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200, response.json()
        assert mock_delete_announcement.call_args.kwargs["announcement_id"] == announcement_id

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.announcements.service.AdminAnnouncementService.publish_announcement")
    def test_publish_announcement_uses_update_permission(
        self,
        mock_publish_announcement,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["announcements:update"])
        announcement_id = uuid.uuid4()
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"announcements:update"}
        mock_publish_announcement.return_value = MagicMock(
            model_dump=lambda: {
                "announcement": {
                    "id": str(announcement_id),
                    "title": "Maintenance",
                    "content": "We will maintain the service",
                    "platform": "all",
                    "enabled": True,
                    "display_type": "modal",
                    "status": "published",
                    "priority": 10,
                    "cover_url": None,
                    "start_at": None,
                    "end_at": None,
                    "published_at": datetime.now(timezone.utc).isoformat(),
                    "archived_at": None,
                    "created_by": str(admin.id),
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
            }
        )
        token = create_admin_jwt(admin)

        response = client.post(
            f"/v1/admin/announcements/{announcement_id}/publish",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200, response.json()
        assert mock_publish_announcement.call_args.kwargs["announcement_id"] == announcement_id

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    def test_upload_announcement_image_rejects_non_image(
        self,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["announcements:create"])
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"announcements:create"}
        token = create_admin_jwt(admin)

        response = client.post(
            "/v1/admin/announcements/upload-image",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": ("bad.html", b"<script>alert(1)</script>", "text/html")},
        )

        assert response.status_code == 400
        assert response.json()["error"]["code"] == "INVALID_ANNOUNCEMENT_IMAGE_FORMAT"


class TestAdminConfigService:
    async def test_account_creation_config_save_and_read(self):
        session = MagicMock()
        session.flush = AsyncMock()
        session.refresh = AsyncMock()
        service = AdminConfigService(session)
        service._get_config = AsyncMock(return_value=None)
        admin = mock_admin()

        with patch("app.modules.admin.configs.service.AdminAuditService.log_action", new_callable=AsyncMock) as mock_log:
            response = await service.update_account_creation_config(
                data=AccountCreationConfigUpdateRequest(initial_credits=25),
                admin=admin,
                request=None,
            )

        stored = session.add.call_args.args[0]
        assert stored.config_key == "account_creation"
        assert stored.config_value == {"initial_credits": 25}
        assert response.initial_credits == 25
        mock_log.assert_awaited_once()

    async def test_old_photo_restore_config_save_and_read(self):
        session = MagicMock()
        session.flush = AsyncMock()
        session.refresh = AsyncMock()
        service = AdminConfigService(session)
        service._get_config = AsyncMock(return_value=None)
        admin = mock_admin()

        with patch("app.modules.admin.configs.service.AdminAuditService.log_action", new_callable=AsyncMock) as mock_log:
            response = await service.update_old_photo_restore_config(
                data=OldPhotoRestoreConfigUpdateRequest(prompt=" custom restore prompt "),
                admin=admin,
                request=None,
            )

        stored = session.add.call_args.args[0]
        assert stored.config_key == "old_photo_restore"
        assert stored.config_value == {"prompt": "custom restore prompt"}
        assert response.prompt == "custom restore prompt"
        assert response.is_default is False
        mock_log.assert_awaited_once()

    async def test_old_photo_restore_config_empty_value_falls_back_to_default(self):
        service = AdminConfigService(MagicMock())
        config = mock_config(
            config_key="old_photo_restore",
            config_value={"prompt": "   "},
        )

        response = service._old_photo_restore_response(config)

        assert response.is_default is True
        assert "高清修复与自然彩色化" in response.prompt

    async def test_upsert_config_updates_jsonb_value_and_writes_audit(self):
        session = AsyncMock()
        config = mock_config(config_value=False)
        service = AdminConfigService(session)
        service._get_config = AsyncMock(return_value=config)
        admin = mock_admin()
        data = AdminConfigUpdateRequest(value={"enabled": True}, description="maintenance switch")

        with patch("app.modules.admin.configs.service.AdminAuditService.log_action", new_callable=AsyncMock) as mock_log:
            response = await service.upsert_config(
                key="maintenance_mode",
                data=data,
                admin=admin,
                request=None,
            )

        assert config.config_value == {"enabled": True}
        assert config.updated_by == admin.id
        assert response.config.value == {"enabled": True}
        mock_log.assert_awaited_once()
        assert mock_log.call_args.kwargs["action"] == "config.update"


class TestAdminSecureConfigService:
    def test_image_model_timeout_above_balanced_limit_is_rejected(self):
        with pytest.raises(Exception):
            ImageModelSecureConfigUpdateRequest(
                enabled=True,
                provider="openai_compatible",
                base_url="https://api.openai.com/v1",
                api_key="sk-new-secret",
                model="gpt-image-2",
                timeout_seconds=301,
            )

    async def test_smtp_password_save_requires_encryption_key(self, monkeypatch):
        monkeypatch.delenv("CONFIG_ENCRYPTION_KEY", raising=False)
        from app.core.config import get_settings
        get_settings.cache_clear()

        session = MagicMock()
        service = AdminSecureConfigService(session)
        service._get_config = AsyncMock(return_value=None)

        with (
            patch("app.modules.admin.configs.secure_service.has_config_encryption_key", return_value=False),
            pytest.raises(Exception) as exc_info,
        ):
            await service.update_smtp(
                data=SmtpSecureConfigUpdateRequest(
                    enabled=True,
                    host="smtp.example.com",
                    port=465,
                    username="noreply@example.com",
                    password="smtp-secret",
                    from_email="noreply@example.com",
                    from_name="AI Image App",
                    use_tls=False,
                    use_ssl=True,
                    timeout_seconds=10,
                    code_subject="Code",
                    code_template="Code {code}",
                ),
                admin=mock_admin(),
            )
        assert exc_info.value.code == "CONFIG_ENCRYPTION_KEY_NOT_CONFIGURED"

    async def test_smtp_password_is_encrypted_and_masked(self, monkeypatch):
        monkeypatch.setenv("CONFIG_ENCRYPTION_KEY", "test-encryption-key")
        from app.core.config import get_settings
        get_settings.cache_clear()

        session = MagicMock()
        session.flush = AsyncMock()
        session.refresh = AsyncMock()
        service = AdminSecureConfigService(session)
        service._get_config = AsyncMock(return_value=None)
        admin = mock_admin()
        data = SmtpSecureConfigUpdateRequest(
            enabled=True,
            host="smtp.example.com",
            port=465,
            username="noreply@example.com",
            password="smtp-secret",
            from_email="noreply@example.com",
            from_name="AI Image App",
            use_tls=False,
            use_ssl=True,
            timeout_seconds=10,
            code_subject="Code",
            code_template="Code {code}",
        )

        with patch("app.modules.admin.configs.secure_service.AdminAuditService.log_action", new_callable=AsyncMock):
            response = await service.update_smtp(data=data, admin=admin)

        stored = session.add.call_args.args[0]
        stored_value = stored.config_value
        assert stored_value["password_ciphertext"] != "smtp-secret"
        assert decrypt_config_value(stored_value["password_ciphertext"]) == "smtp-secret"
        assert response.password_configured is True
        assert "password_ciphertext" not in response.model_dump()
        assert "smtp-secret" not in str(response.model_dump())

    async def test_smtp_test_uses_async_internal_config(self):
        session = MagicMock()
        service = AdminSecureConfigService(session)
        service.get_smtp_internal = AsyncMock(
            return_value=SmtpInternalConfig(
                enabled=True,
                host="smtp.example.com",
                port=465,
                username="noreply@example.com",
                password="smtp-secret",
                from_email="noreply@example.com",
                from_name="AI Image App",
                use_tls=False,
                use_ssl=True,
                timeout_seconds=10,
                code_subject="Code",
                code_template="Code {code}",
            )
        )

        with (
            patch("app.modules.admin.configs.secure_service.generate_code", return_value="123456"),
            patch("app.modules.admin.configs.secure_mail.SmtpMailer.send_verification_code") as mock_send,
        ):
            response = await service.test_smtp(to_email="target@example.com")

        assert response.ok is True
        service.get_smtp_internal.assert_awaited_once()
        mock_send.assert_called_once_with(
            to_email="target@example.com",
            code="123456",
            minutes=10,
        )

    async def test_image_model_api_key_save_requires_encryption_key(self, monkeypatch):
        monkeypatch.delenv("CONFIG_ENCRYPTION_KEY", raising=False)
        from app.core.config import get_settings
        get_settings.cache_clear()

        session = MagicMock()
        service = AdminSecureConfigService(session)
        service._get_config = AsyncMock(return_value=None)

        with (
            patch("app.modules.admin.configs.secure_service.has_config_encryption_key", return_value=False),
            pytest.raises(Exception) as exc_info,
        ):
            await service.update_image_model(
                data=ImageModelSecureConfigUpdateRequest(
                    enabled=True,
                    provider="openai_compatible",
                    base_url="https://api.openai.com/v1",
                    api_key="sk-new-secret",
                    model="gpt-image-2",
                    timeout_seconds=120,
                ),
                admin=mock_admin(),
            )
        assert exc_info.value.code == "CONFIG_ENCRYPTION_KEY_NOT_CONFIGURED"

    async def test_image_model_empty_api_key_keeps_existing_ciphertext(self, monkeypatch):
        monkeypatch.setenv("CONFIG_ENCRYPTION_KEY", "test-encryption-key")
        from app.core.config import get_settings
        get_settings.cache_clear()

        existing_ciphertext = encrypt_config_value("sk-old-secret")
        config = mock_config(
            config_key="image_model",
            config_value={
                "enabled": True,
                "provider": "openai_compatible",
                "base_url": "https://api.openai.com/v1",
                "api_key_ciphertext": existing_ciphertext,
                "model": "gpt-image-2",
                "timeout_seconds": 120,
            },
        )
        session = MagicMock()
        session.flush = AsyncMock()
        session.refresh = AsyncMock()
        service = AdminSecureConfigService(session)
        service._get_config = AsyncMock(return_value=config)
        admin = mock_admin()

        with patch("app.modules.admin.configs.secure_service.AdminAuditService.log_action", new_callable=AsyncMock):
            await service.update_image_model(
                data=ImageModelSecureConfigUpdateRequest(
                    enabled=True,
                    provider="openai_compatible",
                    base_url="https://api.openai.com/v1",
                    api_key="",
                    model="gpt-image-2",
                    timeout_seconds=120,
                ),
                admin=admin,
            )

        assert config.config_value["api_key_ciphertext"] == existing_ciphertext

    async def test_image_model_root_base_url_is_normalized_on_save(self, monkeypatch):
        monkeypatch.setenv("CONFIG_ENCRYPTION_KEY", "test-encryption-key")
        from app.core.config import get_settings
        get_settings.cache_clear()

        existing_ciphertext = encrypt_config_value("sk-old-secret")
        config = mock_config(
            config_key="image_model",
            config_value={
                "enabled": True,
                "provider": "openai_compatible",
                "base_url": "https://api.openai.com/v1",
                "api_key_ciphertext": existing_ciphertext,
                "model": "gpt-image-2",
                "timeout_seconds": 120,
            },
        )
        session = MagicMock()
        session.flush = AsyncMock()
        session.refresh = AsyncMock()
        service = AdminSecureConfigService(session)
        service._get_config = AsyncMock(return_value=config)

        with patch("app.modules.admin.configs.secure_service.AdminAuditService.log_action", new_callable=AsyncMock):
            response = await service.update_image_model(
                data=ImageModelSecureConfigUpdateRequest(
                    enabled=True,
                    provider="openai_compatible",
                    base_url="https://www.codex2api.com/",
                    api_key="",
                    model="gpt-image-2",
                    timeout_seconds=120,
                ),
                admin=mock_admin(),
            )

        assert config.config_value["base_url"] == "https://www.codex2api.com/v1"
        assert response.base_url == "https://www.codex2api.com/v1"

    async def test_backup_image_model_api_key_is_encrypted_and_masked(self, monkeypatch):
        monkeypatch.setenv("CONFIG_ENCRYPTION_KEY", "test-encryption-key")
        from app.core.config import get_settings
        get_settings.cache_clear()

        session = MagicMock()
        session.flush = AsyncMock()
        session.refresh = AsyncMock()
        service = AdminSecureConfigService(session)
        service._get_config = AsyncMock(return_value=None)

        with patch("app.modules.admin.configs.secure_service.AdminAuditService.log_action", new_callable=AsyncMock):
            response = await service.update_image_model(
                data=ImageModelSecureConfigUpdateRequest(
                    enabled=True,
                    provider="openai_compatible",
                    base_url="https://api.openai.com/v1",
                    api_key="sk-primary-secret",
                    model="gpt-image-2",
                    timeout_seconds=120,
                    backup_image_model_enabled=True,
                    backup_image_model_base_url="https://grsaiapi.com/v1/api/generate",
                    backup_image_model_api_key="grsai-secret",
                    backup_image_model_name="gpt-image-2-vip",
                    backup_image_model_reply_type="json",
                ),
                admin=mock_admin(),
            )

        stored = session.add.call_args.args[0]
        stored_value = stored.config_value
        ciphertext = stored_value["backup_image_model_api_key_ciphertext"]
        assert ciphertext != "grsai-secret"
        assert decrypt_config_value(ciphertext) == "grsai-secret"
        assert stored_value["backup_image_model_base_url"] == "https://grsaiapi.com"
        assert response.backup_image_model_api_key_configured is True
        assert "backup_image_model_api_key_ciphertext" not in response.model_dump()
        assert "grsai-secret" not in str(response.model_dump())

    async def test_backup_image_model_empty_key_keeps_existing_and_clear_removes(self, monkeypatch):
        monkeypatch.setenv("CONFIG_ENCRYPTION_KEY", "test-encryption-key")
        from app.core.config import get_settings
        get_settings.cache_clear()

        existing_ciphertext = encrypt_config_value("grsai-old-secret")
        config = mock_config(
            config_key="image_model",
            config_value={
                "enabled": True,
                "provider": "openai_compatible",
                "base_url": "https://api.openai.com/v1",
                "api_key_ciphertext": encrypt_config_value("sk-old-secret"),
                "model": "gpt-image-2",
                "timeout_seconds": 120,
                "backup_image_model_enabled": True,
                "backup_image_model_base_url": "https://grsaiapi.com",
                "backup_image_model_api_key_ciphertext": existing_ciphertext,
                "backup_image_model_name": "gpt-image-2",
                "backup_image_model_reply_type": "json",
            },
        )
        session = MagicMock()
        session.flush = AsyncMock()
        session.refresh = AsyncMock()
        service = AdminSecureConfigService(session)
        service._get_config = AsyncMock(return_value=config)

        with patch("app.modules.admin.configs.secure_service.AdminAuditService.log_action", new_callable=AsyncMock):
            await service.update_image_model(
                data=ImageModelSecureConfigUpdateRequest(
                    enabled=True,
                    provider="openai_compatible",
                    base_url="https://api.openai.com/v1",
                    api_key="",
                    model="gpt-image-2",
                    timeout_seconds=120,
                    backup_image_model_enabled=True,
                    backup_image_model_base_url="https://grsaiapi.com",
                    backup_image_model_api_key="",
                    backup_image_model_name="gpt-image-2",
                    backup_image_model_reply_type="json",
                ),
                admin=mock_admin(),
            )

        assert config.config_value["backup_image_model_api_key_ciphertext"] == existing_ciphertext

        with patch("app.modules.admin.configs.secure_service.AdminAuditService.log_action", new_callable=AsyncMock):
            await service.update_image_model(
                data=ImageModelSecureConfigUpdateRequest(
                    enabled=True,
                    provider="openai_compatible",
                    base_url="https://api.openai.com/v1",
                    api_key="",
                    model="gpt-image-2",
                    timeout_seconds=120,
                    backup_image_model_enabled=False,
                    backup_image_model_base_url="https://grsaiapi.com",
                    backup_image_model_api_key="",
                    backup_image_model_clear_api_key=True,
                    backup_image_model_name="gpt-image-2",
                    backup_image_model_reply_type="json",
                ),
                admin=mock_admin(),
            )

        assert config.config_value["backup_image_model_api_key_ciphertext"] == ""


class TestAdminAnnouncementService:
    async def test_delete_announcement_disables_and_writes_audit(self):
        session = AsyncMock()
        announcement = mock_announcement(enabled=True)
        service = AdminAnnouncementService(session)
        service._get_announcement_or_404 = AsyncMock(return_value=announcement)
        admin = mock_admin()

        with patch("app.modules.admin.announcements.service.AdminAuditService.log_action", new_callable=AsyncMock) as mock_log:
            response = await service.delete_announcement(
                announcement_id=announcement.id,
                admin=admin,
                request=None,
            )

        assert announcement.enabled is False
        assert response.announcement.enabled is False
        mock_log.assert_awaited_once()
        assert mock_log.call_args.kwargs["action"] == "announcement.delete"
        assert mock_log.call_args.kwargs["metadata"] == {"delete_strategy": "disable"}
