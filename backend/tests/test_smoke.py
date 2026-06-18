"""
Health & endpoint smoke-test for the backend.
Run with: python -m pytest tests/test_smoke.py -v
Or directly: python tests/test_smoke.py
"""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

# Must set env BEFORE importing app
import os
os.environ.setdefault("APP_ENV", "testing")
os.environ.setdefault("SUPABASE_JWT_SECRET", "test-jwt-secret-for-testing-only")

from app.main import app
from app.core.security import create_access_token

# ─── Fixtures ────────────────────────────────────────────────────────────────


@pytest.fixture
def client():
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def test_user_id() -> uuid.UUID:
    return uuid.UUID("a1b2c3d4-e5f6-7890-abcd-ef1234567890")


@pytest.fixture
def jwt_secret() -> str:
    return "test-jwt-secret-for-testing-only"


@pytest.fixture
def valid_token(test_user_id: uuid.UUID, jwt_secret: str) -> str:
    payload = {
        "sub": str(test_user_id),
        "email": "test@example.com",
        "user_metadata": {"name": "Test User"},
    }
    return create_access_token(payload, jwt_secret, expires_delta=None)


@pytest.fixture
def auth_headers(valid_token: str) -> dict:
    return {"Authorization": f"Bearer {valid_token}"}


# ─── Helpers ────────────────────────────────────────────────────────────────


def _mock_user(test_user_id: uuid.UUID):
    user = MagicMock()
    user.id = test_user_id
    user.email = "test@example.com"
    user.nickname = "Test User"
    user.avatar_url = None
    return user


def _mock_wallet(balance: int = 0):
    wallet = MagicMock()
    wallet.balance = balance
    return wallet


def _mock_subscription():
    from datetime import datetime, timedelta, timezone
    sub = MagicMock()
    sub.product_id = "pro_monthly"
    sub.monthly_quota = 300
    sub.used_quota = 42
    sub.remaining_quota = 258
    sub.current_period_end = datetime.now(timezone.utc) + timedelta(days=30)
    return sub


def _mock_asset(asset_id: uuid.UUID, user_id: uuid.UUID | None = None):
    asset = MagicMock()
    asset.id = asset_id
    asset.user_id = user_id or uuid.uuid4()
    asset.type = "original"
    asset.storage_bucket = "image-app"
    asset.storage_key = f"users/{uuid.uuid4()}/original/{asset_id}.png"
    asset.public_url = None
    asset.mime_type = "image/png"
    asset.width = None
    asset.height = None
    asset.file_size = 2048000
    asset.checksum = None
    asset.created_at = MagicMock(isoformat=lambda: "2026-06-11T00:00:00Z")
    return asset


# ─── Health Tests ────────────────────────────────────────────────────────────


class TestHealthEndpoint:
    def test_health_returns_200(self, client: TestClient):
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "timestamp" in data
        assert "version" in data
        assert "environment" in data


# ─── Demo Tests ─────────────────────────────────────────────────────────────


class TestDemoEndpoints:
    def test_demo_success(self, client: TestClient):
        response = client.get("/api/demo/success")
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "data" in data
        assert data["data"]["message"] == "ok"

    def test_demo_error_unknown_code(self, client: TestClient):
        response = client.get("/api/demo/error?code=UNKNOWN")
        # Unknown code → AppException(INVALID_CODE, status=400)
        assert response.status_code == 400
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == "UNKNOWN"

    def test_demo_validation_error(self, client: TestClient):
        response = client.get("/api/demo/validation?required_field=ab")
        assert response.status_code == 422
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == "VALIDATION_ERROR"


# ─── Auth Tests ─────────────────────────────────────────────────────────────


class TestAuthMiddleware:
    def test_missing_auth_header_returns_403(self, client: TestClient):
        response = client.get("/v1/me")
        assert response.status_code == 403

    def test_invalid_token_returns_401(self, client: TestClient):
        response = client.get("/v1/me", headers={"Authorization": "Bearer invalid.token.here"})
        assert response.status_code == 401
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == "UNAUTHORIZED"


# ─── Me Endpoint Tests ───────────────────────────────────────────────────────


class TestMeEndpoint:
    @patch("app.modules.users.service.UserRepository")
    @patch("app.modules.users.service.BillingRepository")
    def test_get_me_returns_user_data(
        self, mock_billing_cls, mock_user_cls, client, auth_headers, test_user_id
    ):
        mock_user = _mock_user(test_user_id)
        mock_user_repo = AsyncMock()
        mock_user_repo.get_or_create = AsyncMock(return_value=mock_user)
        mock_billing_repo = AsyncMock()
        mock_billing_repo.create_wallet_if_not_exists = AsyncMock(return_value=_mock_wallet())

        with patch("app.modules.users.service.UserRepository", return_value=mock_user_repo), \
             patch("app.modules.users.service.BillingRepository", return_value=mock_billing_repo):
            response = client.get("/v1/me", headers=auth_headers)

        assert response.status_code == 200, f"Response: {response.json()}"
        data = response.json()["data"]
        assert data["id"] == str(test_user_id)
        assert data["email"] == "test@example.com"
        assert data["nickname"] == "Test User"

    @patch("app.modules.users.service.UserRepository")
    @patch("app.modules.users.service.BillingRepository")
    def test_get_me_entitlements_returns_balance_and_subscription(
        self, mock_billing_cls, mock_user_cls, client, auth_headers, test_user_id
    ):
        mock_user = _mock_user(test_user_id)
        mock_user_repo = AsyncMock()
        mock_user_repo.get_or_create = AsyncMock(return_value=mock_user)
        mock_billing_repo = AsyncMock()
        mock_billing_repo.create_wallet_if_not_exists = AsyncMock(return_value=_mock_wallet(balance=120))
        mock_billing_repo.get_active_subscription = AsyncMock(return_value=_mock_subscription())

        with patch("app.modules.users.service.UserRepository", return_value=mock_user_repo), \
             patch("app.modules.users.service.BillingRepository", return_value=mock_billing_repo):
            response = client.get("/v1/me/entitlements", headers=auth_headers)

        assert response.status_code == 200, f"Response: {response.json()}"
        data = response.json()["data"]
        assert data["credit_balance"] == 120
        assert data["subscription"]["active"] is True
        assert data["subscription"]["monthly_quota"] == 300
        assert data["subscription"]["used_quota"] == 42
        assert data["subscription"]["remaining_quota"] == 258

    @patch("app.modules.users.service.UserRepository")
    @patch("app.modules.users.service.BillingRepository")
    def test_get_me_entitlements_no_subscription(
        self, mock_billing_cls, mock_user_cls, client, auth_headers, test_user_id
    ):
        mock_user = _mock_user(test_user_id)
        mock_user_repo = AsyncMock()
        mock_user_repo.get_or_create = AsyncMock(return_value=mock_user)
        mock_billing_repo = AsyncMock()
        mock_billing_repo.create_wallet_if_not_exists = AsyncMock(return_value=_mock_wallet(balance=0))
        mock_billing_repo.get_active_subscription = AsyncMock(return_value=None)

        with patch("app.modules.users.service.UserRepository", return_value=mock_user_repo), \
             patch("app.modules.users.service.BillingRepository", return_value=mock_billing_repo):
            response = client.get("/v1/me/entitlements", headers=auth_headers)

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["credit_balance"] == 0
        assert data["subscription"]["active"] is False
        assert data["subscription"]["product_id"] is None


# ─── Assets Schema Validation Tests ──────────────────────────────────────────


class TestAssetsValidation:
    def test_upload_url_rejects_unsupported_mime_type(self, client, auth_headers):
        response = client.post(
            "/v1/assets/upload-url",
            json={"type": "original", "mime_type": "image/gif", "file_size": 1024, "filename": "x.gif"},
            headers=auth_headers,
        )
        assert response.status_code == 422
        data = response.json()
        assert data["success"] is False
        assert "VALIDATION_ERROR" in data["error"]["code"]

    def test_upload_url_rejects_unsupported_type(self, client, auth_headers):
        response = client.post(
            "/v1/assets/upload-url",
            json={"type": "thumbnail", "mime_type": "image/png", "file_size": 1024, "filename": "x.png"},
            headers=auth_headers,
        )
        assert response.status_code == 422

    def test_upload_url_rejects_file_too_large(self, client, auth_headers):
        response = client.post(
            "/v1/assets/upload-url",
            json={
                "type": "original",
                "mime_type": "image/png",
                "file_size": 25 * 1024 * 1024,  # 25 MB > 20 MB limit
                "filename": "large.png",
            },
            headers=auth_headers,
        )
        assert response.status_code == 422

    def test_upload_url_rejects_missing_fields(self, client, auth_headers):
        response = client.post(
            "/v1/assets/upload-url",
            json={"type": "original"},
            headers=auth_headers,
        )
        assert response.status_code == 422

    def test_confirm_rejects_invalid_dimensions(self, client, auth_headers):
        response = client.post(
            "/v1/assets/confirm",
            json={
                "asset_id": str(uuid.uuid4()),
                "width": 0,
                "height": 1024,
            },
            headers=auth_headers,
        )
        assert response.status_code == 422


# ─── Assets Endpoint Tests ───────────────────────────────────────────────────


class TestAssetsEndpoints:
    @patch("app.modules.assets.service.AssetRepository")
    @patch("app.modules.assets.service.r2_storage")
    def test_create_upload_url_returns_presigned_url(
        self, mock_r2, mock_asset_repo_cls, client, auth_headers
    ):
        asset_id = uuid.uuid4()
        mock_repo = AsyncMock()
        mock_repo.create_asset = AsyncMock(return_value=MagicMock(id=asset_id))
        mock_r2.generate_storage_key.return_value = f"users/test/{asset_id}/original/test.png"
        mock_r2.generate_upload_url.return_value = "https://r2.example.com/presigned"

        with patch("app.modules.assets.service.AssetRepository", return_value=mock_repo):
            response = client.post(
                "/v1/assets/upload-url",
                json={
                    "type": "original",
                    "mime_type": "image/png",
                    "file_size": 2048000,
                    "filename": "test.png",
                },
                headers=auth_headers,
            )

        assert response.status_code == 200, f"Response: {response.json()}"
        data = response.json()["data"]
        assert "upload_url" in data
        assert "asset_id" in data
        assert "storage_key" in data
        assert data["asset_id"] == str(asset_id)
        assert "original" in data["storage_key"]

    @patch("app.modules.assets.service.AssetRepository")
    @patch("app.modules.assets.service.r2_storage")
    def test_confirm_upload_returns_public_url(
        self, mock_r2, mock_asset_repo_cls, client, auth_headers, test_user_id
    ):
        asset_id = uuid.uuid4()
        public_url = "https://cdn.example.com/users/test/original/test.png"
        mock_asset = MagicMock()
        mock_asset.id = asset_id
        mock_asset.storage_key = f"users/{test_user_id}/original/{asset_id}.png"

        mock_repo = AsyncMock()
        mock_repo.get_user_asset = AsyncMock(return_value=mock_asset)
        mock_repo.update = AsyncMock(return_value=MagicMock(id=asset_id))
        mock_r2.object_exists.return_value = True
        mock_r2.get_public_url.return_value = public_url

        with patch("app.modules.assets.service.AssetRepository", return_value=mock_repo):
            response = client.post(
                "/v1/assets/confirm",
                json={
                    "asset_id": str(asset_id),
                    "width": 1024,
                    "height": 1024,
                    "checksum": "abc123",
                },
                headers=auth_headers,
            )

        assert response.status_code == 200, f"Response: {response.json()}"
        data = response.json()["data"]
        assert data["asset_id"] == str(asset_id)
        assert data["public_url"] == public_url

    @patch("app.modules.assets.service.AssetRepository")
    def test_confirm_upload_asset_not_found_returns_404(
        self, mock_asset_repo_cls, client, auth_headers
    ):
        mock_repo = AsyncMock()
        mock_repo.get_user_asset = AsyncMock(return_value=None)

        with patch("app.modules.assets.service.AssetRepository", return_value=mock_repo):
            response = client.post(
                "/v1/assets/confirm",
                json={
                    "asset_id": str(uuid.uuid4()),
                    "width": 1024,
                    "height": 1024,
                },
                headers=auth_headers,
            )

        assert response.status_code == 404
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == "ASSET_NOT_FOUND"

    @patch("app.modules.assets.service.AssetRepository")
    def test_get_asset_returns_asset_data(
        self, mock_asset_repo_cls, client, auth_headers, test_user_id
    ):
        asset_id = uuid.uuid4()
        mock_asset = _mock_asset(asset_id, test_user_id)
        mock_asset.public_url = "https://cdn.example.com/test.png"
        mock_asset.width = 1024
        mock_asset.height = 768

        mock_repo = AsyncMock()
        mock_repo.get_user_asset = AsyncMock(return_value=mock_asset)

        with patch("app.modules.assets.service.AssetRepository", return_value=mock_repo):
            response = client.get(f"/v1/assets/{asset_id}", headers=auth_headers)

        assert response.status_code == 200, f"Response: {response.json()}"
        data = response.json()["data"]
        assert data["id"] == str(asset_id)
        assert data["type"] == "original"
        assert data["width"] == 1024
        assert data["height"] == 768

    @patch("app.modules.assets.service.AssetRepository")
    def test_get_asset_not_found_returns_404(self, mock_asset_repo_cls, client, auth_headers):
        mock_repo = AsyncMock()
        mock_repo.get_user_asset = AsyncMock(return_value=None)

        with patch("app.modules.assets.service.AssetRepository", return_value=mock_repo):
            response = client.get(f"/v1/assets/{uuid.uuid4()}", headers=auth_headers)

        assert response.status_code == 404
        data = response.json()
        assert data["error"]["code"] == "ASSET_NOT_FOUND"

    def test_get_asset_no_auth_returns_403(self, client):
        response = client.get(f"/v1/assets/{uuid.uuid4()}")
        assert response.status_code == 403


# ─── Response Format Tests ───────────────────────────────────────────────────


class TestResponseFormat:
    def test_all_endpoints_return_unified_success_format(self, client: TestClient):
        response = client.get("/api/demo/success")
        data = response.json()
        assert "success" in data
        assert "data" in data
        assert data["success"] is True
        assert "error" not in data

    def test_all_endpoints_return_unified_error_format(self, client: TestClient):
        response = client.get("/api/demo/error?code=INTERNAL_SERVER_ERROR")
        data = response.json()
        assert "success" in data
        assert "error" in data
        assert data["success"] is False
        assert "code" in data["error"]
        assert "message" in data["error"]


if __name__ == "__main__":
    import sys
    sys.exit(pytest.main([__file__, "-v"]))
