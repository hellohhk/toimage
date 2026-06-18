"""
Shared pytest fixtures for backend API tests.

Set APP_ENV=testing before importing the app so that the app is
created in test mode (disables DB connection at import time).
"""

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

# Must be set BEFORE importing app
import os
os.environ.setdefault("APP_ENV", "testing")
os.environ.setdefault("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/image_app_test")
os.environ.setdefault("SUPABASE_JWT_SECRET", "test-jwt-secret-for-testing-only")
os.environ.setdefault("ADMIN_JWT_SECRET", "test-admin-jwt-secret-for-testing-only")
os.environ.setdefault("USER_JWT_SECRET", "test-user-jwt-secret-for-testing-only")
os.environ.setdefault("SMS_PROVIDER", "mock")
os.environ.setdefault("SMS_CODE_RESEND_INTERVAL_SECONDS", "0")

from app.main import app
from app.core.security import TokenValidationError
from app.modules.auth.dependencies import (
    get_current_user_id,
    require_active_user,
    user_security,
    user_unauthorized,
)
from app.modules.auth.security import create_user_access_token, decode_user_access_token


def _user_for_test_token(user_id: uuid.UUID, email: str):
    user = MagicMock()
    user.id = user_id
    user.email = email
    user.phone = None
    user.nickname = email.split("@", 1)[0]
    user.avatar_url = None
    user.status = "active"
    user.email_verified = True
    user.phone_verified = False
    user.last_login_at = None
    user.created_at = datetime.now(timezone.utc)
    user.updated_at = datetime.now(timezone.utc)
    return user


async def _test_require_active_user(credentials=Depends(user_security)):
    if credentials is None:
        raise user_unauthorized()
    try:
        payload = decode_user_access_token(credentials.credentials)
        return _user_for_test_token(
            uuid.UUID(str(payload["sub"])),
            str(payload.get("email") or "test@example.com"),
        )
    except (TokenValidationError, ValueError, KeyError) as exc:
        raise user_unauthorized("Invalid user token") from exc


async def _test_get_current_user_id(user=Depends(_test_require_active_user)) -> uuid.UUID:
    return user.id


# ─── FastAPI client ────────────────────────────────────────────────────────────

@pytest.fixture
def client() -> TestClient:
    app.dependency_overrides[require_active_user] = _test_require_active_user
    app.dependency_overrides[get_current_user_id] = _test_get_current_user_id
    try:
        with TestClient(app, raise_server_exceptions=False) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(require_active_user, None)
        app.dependency_overrides.pop(get_current_user_id, None)


# ─── User fixtures ───────────────────────────────────────────────────────────

@pytest.fixture
def user_a_id() -> uuid.UUID:
    return uuid.UUID("a1b2c3d4-e5f6-7890-abcd-ef1234567890")


@pytest.fixture
def user_b_id() -> uuid.UUID:
    """A second user for cross-user isolation tests."""
    return uuid.UUID("b2c3d4e5-f6a7-8901-bcde-f12345678901")


@pytest.fixture
def jwt_secret() -> str:
    return "test-jwt-secret-for-testing-only"


@pytest.fixture
def token_a(user_a_id: uuid.UUID) -> str:
    return create_user_access_token(_user_for_test_token(user_a_id, "alice@example.com"))


@pytest.fixture
def token_b(user_b_id: uuid.UUID) -> str:
    return create_user_access_token(_user_for_test_token(user_b_id, "bob@example.com"))


@pytest.fixture
def auth_a(token_a: str) -> dict:
    return {"Authorization": f"Bearer {token_a}"}


@pytest.fixture
def auth_b(token_b: str) -> dict:
    return {"Authorization": f"Bearer {token_b}"}


# ─── Mock model helpers ─────────────────────────────────────────────────────

def mock_user(user_id: uuid.UUID, **kwargs):
    u = MagicMock()
    u.id = user_id
    u.email = kwargs.get("email", "test@example.com")
    u.phone = kwargs.get("phone")
    u.nickname = kwargs.get("nickname", "Test User")
    u.avatar_url = kwargs.get("avatar_url")
    u.status = kwargs.get("status", "active")
    u.email_verified = kwargs.get("email_verified", True)
    u.phone_verified = kwargs.get("phone_verified", False)
    u.last_login_at = kwargs.get("last_login_at")
    u.created_at = kwargs.get("created_at", datetime.now(timezone.utc))
    u.updated_at = kwargs.get("updated_at", datetime.now(timezone.utc))
    return u


def mock_wallet(balance: int = 0):
    w = MagicMock()
    w.balance = balance
    w.id = uuid.uuid4()
    w.user_id = uuid.uuid4()
    return w


def mock_subscription(
    product_id: str = "pro_monthly",
    monthly_quota: int = 300,
    used_quota: int = 0,
    active: bool = True,
):
    s = MagicMock()
    s.product_id = product_id
    s.monthly_quota = monthly_quota
    s.used_quota = used_quota
    s.remaining_quota = monthly_quota - used_quota
    s.status = "active" if active else "expired"
    s.current_period_end = datetime.now(timezone.utc) + timedelta(days=30)
    return s


def mock_asset(
    asset_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
    type_: str = "original",
    public_url: str | None = None,
    **kwargs,
):
    a = MagicMock()
    a.id = asset_id or uuid.uuid4()
    a.user_id = user_id or uuid.uuid4()
    a.type = type_
    a.storage_bucket = "test-bucket"
    a.storage_key = f"users/{a.user_id}/{type_}/{a.id}.png"
    a.public_url = public_url
    a.mime_type = "image/png"
    a.width = 1024
    a.height = 1024
    a.file_size = 2048000
    a.checksum = "abc123"
    a.deleted_at = kwargs.get("deleted_at")
    a.deleted_by = kwargs.get("deleted_by")
    a.delete_reason = kwargs.get("delete_reason")
    a.created_at = MagicMock()
    a.created_at.isoformat = lambda: datetime.now(timezone.utc).isoformat()
    return a


def mock_job(
    job_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
    job_type: str = "text_to_image",
    status: str = "pending",
    prompt: str = "a cute cat",
    cost: int = 2,
    sub_quota: int = 0,
    credits_used: int = 0,
):
    j = MagicMock()
    j.id = job_id or uuid.uuid4()
    j.user_id = user_id or uuid.uuid4()
    j.type = job_type
    j.status = status
    j.prompt = prompt
    j.negative_prompt = None
    j.model_name = "imagen-3"
    j.aspect_ratio = "1:1"
    j.image_size = "1024x1024"
    j.quality = "high"
    j.output_format = "png"
    j.result_count = 1
    j.credits_cost = cost
    j.subscription_quota_used = sub_quota
    j.credits_used = credits_used
    j.error_code = None
    j.error_message = None
    j.created_at = datetime.now(timezone.utc)
    j.updated_at = datetime.now(timezone.utc)
    j.queued_at = None
    j.started_at = None
    j.finished_at = None
    j.extra_metadata = None
    j.job_assets = []
    return j
