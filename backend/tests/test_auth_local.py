import asyncio
import os
from pathlib import Path
from unittest.mock import AsyncMock, patch

import psycopg2
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from psycopg2 import sql
from sqlalchemy import select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core import dependencies as core_dependencies
from app.core.config import get_settings
from app.main import app
from app.modules.admin.configs.secure_schemas import SmtpInternalConfig
from app.modules.auth import dependencies as auth_dependencies
from app.modules.auth.security import verify_code
from app.modules.admin.models import AppConfig
from app.modules.billing.models import CreditTransaction, CreditWallet
from app.modules.users.models import LoginLog, User, VerificationCode


AUTH_TABLES = (
    "admin_audit_logs",
    "admin_role_permissions",
    "admin_users",
    "admin_roles",
    "admin_permissions",
    "app_announcements",
    "app_configs",
    "assets",
    "credit_transactions",
    "credit_wallets",
    "job_assets",
    "job_events",
    "jobs",
    "login_logs",
    "payments",
    "products",
    "refresh_tokens",
    "style_presets",
    "subscriptions",
    "user_bans",
    "users",
    "verification_codes",
)


class DatabaseUnavailable(Exception):
    pass


def _sync_database_url() -> str:
    return (
        os.environ["DATABASE_URL"]
        .replace("postgresql+asyncpg://", "postgresql://", 1)
        .replace("postgres+asyncpg://", "postgresql://", 1)
        .replace("postgres://", "postgresql://", 1)
    )


def _async_database_url() -> str:
    return _sync_database_url().replace("postgresql://", "postgresql+asyncpg://", 1)


def _database_name(database_url: str) -> str:
    name = make_url(database_url).database
    if not name:
        raise RuntimeError("DATABASE_URL must include a database name")
    return name


def _ensure_test_database(database_url: str) -> None:
    url = make_url(database_url)
    database_name = _database_name(database_url)
    if "test" not in database_name.lower():
        pytest.fail(
            f"Refusing to run auth integration tests against non-test database: {database_name}",
        )

    maintenance_url = url.set(database="postgres")
    dsn = maintenance_url.render_as_string(hide_password=False)
    try:
        connection = psycopg2.connect(dsn, connect_timeout=3)
    except psycopg2.OperationalError as exc:
        raise DatabaseUnavailable(str(exc)) from exc

    try:
        connection.autocommit = True
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s",
                (database_name,),
            )
            exists = cursor.fetchone() is not None
            if not exists:
                cursor.execute(
                    sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database_name)),
                )
    finally:
        connection.close()


def _run_migrations(database_url: str) -> None:
    get_settings.cache_clear()
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_config = Config(str(backend_dir / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(backend_dir / "migrations"))
    alembic_database_url = make_url(database_url).set(
        query={"connect_timeout": "3"},
    ).render_as_string(hide_password=False)
    alembic_config.set_main_option("sqlalchemy.url", alembic_database_url)
    command.upgrade(alembic_config, "head")


async def _truncate_tables(session_factory) -> None:
    statement = text(
        f"TRUNCATE TABLE {', '.join(AUTH_TABLES)} RESTART IDENTITY CASCADE",
    )
    async with session_factory() as session:
        await session.execute(statement)
        await session.commit()


async def _user_by_email(session_factory, email: str) -> User:
    async with session_factory() as session:
        result = await session.execute(
            select(User).where(User.email == email.strip().lower()).limit(1),
        )
        user = result.scalar_one()
        session.expunge(user)
        return user


async def _wallet_by_user_id(session_factory, user_id) -> CreditWallet:
    async with session_factory() as session:
        result = await session.execute(
            select(CreditWallet).where(CreditWallet.user_id == user_id).limit(1),
        )
        wallet = result.scalar_one()
        session.expunge(wallet)
        return wallet


async def _latest_credit_transaction(session_factory, user_id) -> CreditTransaction:
    async with session_factory() as session:
        result = await session.execute(
            select(CreditTransaction)
            .where(CreditTransaction.user_id == user_id)
            .order_by(CreditTransaction.created_at.desc())
            .limit(1),
        )
        transaction = result.scalar_one()
        session.expunge(transaction)
        return transaction


async def _set_account_creation_config(session_factory, initial_credits: int) -> None:
    async with session_factory() as session:
        session.add(
            AppConfig(
                config_key="account_creation",
                config_value={"initial_credits": initial_credits},
                description="Initial credits granted when a user account is created",
            ),
        )
        await session.commit()


async def _latest_code(session_factory, email: str, purpose: str) -> VerificationCode:
    async with session_factory() as session:
        result = await session.execute(
            select(VerificationCode)
            .where(
                VerificationCode.target == email.strip().lower(),
                VerificationCode.target_type == "email",
                VerificationCode.purpose == purpose,
            )
            .order_by(VerificationCode.created_at.desc())
            .limit(1),
        )
        code = result.scalar_one()
        session.expunge(code)
        return code


async def _login_log_count(session_factory, email: str, login_type: str, success: bool) -> int:
    async with session_factory() as session:
        result = await session.execute(
            select(LoginLog).where(
                LoginLog.identifier == email.strip().lower(),
                LoginLog.login_type == login_type,
                LoginLog.success == success,
            ),
        )
        return len(list(result.scalars().all()))


async def _set_user_status(session_factory, user_id, status: str) -> None:
    async with session_factory() as session:
        await session.execute(
            update(User).where(User.id == user_id).values(status=status),
        )
        await session.commit()


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture(scope="session")
def auth_database_url() -> str:
    database_url = _sync_database_url()
    try:
        _ensure_test_database(database_url)
        _run_migrations(database_url)
    except DatabaseUnavailable as exc:
        pytest.skip(f"PostgreSQL test database unavailable: {exc}")
    return database_url


@pytest.fixture(scope="session")
def auth_session_factory(auth_database_url: str):
    engine = create_async_engine(
        _async_database_url(),
        poolclass=NullPool,
        connect_args={"timeout": 3},
    )
    session_factory = async_sessionmaker(
        bind=engine,
        expire_on_commit=False,
        autocommit=False,
        autoflush=False,
    )
    yield session_factory
    _run(engine.dispose())


@pytest.fixture(autouse=True)
def clean_auth_database(auth_session_factory) -> None:
    _run(_truncate_tables(auth_session_factory))


@pytest.fixture
def auth_client(auth_session_factory):
    async def override_session():
        async with auth_session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[core_dependencies.get_session] = override_session
    app.dependency_overrides[auth_dependencies.get_session] = override_session
    with TestClient(app, raise_server_exceptions=True) as client:
        yield client
    app.dependency_overrides.pop(core_dependencies.get_session, None)
    app.dependency_overrides.pop(auth_dependencies.get_session, None)


def _register_email(client: TestClient, email: str = "alice@example.com") -> dict:
    with patch("app.modules.auth.service.generate_code", return_value="123456"):
        _send_email_code(client, email, "register")
    response = client.post(
        "/v1/auth/register-email-code",
        json={
            "email": email,
            "code": "123456",
            "password": "correct-password",
            "nickname": "Alice",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _send_email_code(client: TestClient, email: str, purpose: str) -> None:
    response = client.post(
        "/v1/auth/send-email-code",
        json={"email": email, "purpose": purpose},
    )
    assert response.status_code == 200, response.text
    assert response.json()["data"] == {"sent": True}


def _assert_error(response, status_code: int, code: str) -> None:
    assert response.status_code == status_code, response.text
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == code


def test_email_code_register_success(auth_client, auth_session_factory):
    data = _register_email(auth_client)

    assert data["access_token"]
    assert data["refresh_token"]
    assert data["user"]["email"] == "alice@example.com"
    assert data["user"]["status"] == "active"

    user = _run(_user_by_email(auth_session_factory, "alice@example.com"))
    assert user.nickname == "Alice"
    assert user.password_hash


def test_plain_email_register_deprecated(auth_client):
    response = auth_client.post(
        "/v1/auth/register-email",
        json={"email": "alice@example.com", "password": "correct-password", "nickname": "Alice"},
    )

    _assert_error(response, 410, "DEPRECATED_AUTH_METHOD")


def test_send_email_code_stores_hashed_code(auth_client, auth_session_factory):
    _send_email_code(auth_client, "alice@example.com", "register")

    code = _run(_latest_code(auth_session_factory, "alice@example.com", "register"))
    assert code.code_hash
    assert code.code_hash != "000000"
    assert not verify_code("000000", code.code_hash)
    body = auth_client.post(
        "/v1/auth/send-email-code",
        json={"email": "bob@example.com", "purpose": "register"},
    ).json()
    assert "code" not in str(body).lower()


def test_send_email_code_uses_async_smtp_config(auth_client):
    runtime = SmtpInternalConfig(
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

    with (
        patch("app.modules.auth.service.generate_code", return_value="123456"),
        patch(
            "app.modules.auth.service.AdminSecureConfigService.get_smtp_internal",
            new_callable=AsyncMock,
            return_value=runtime,
        ) as mock_get_smtp,
        patch("app.modules.admin.configs.secure_mail.SmtpMailer.send_verification_code") as mock_send,
    ):
        response = auth_client.post(
            "/v1/auth/send-email-code",
            json={"email": "alice@example.com", "purpose": "register"},
        )

    assert response.status_code == 200, response.text
    mock_get_smtp.assert_awaited_once()
    mock_send.assert_called_once_with(
        to_email="alice@example.com",
        code="123456",
        minutes=5,
    )


def test_send_email_code_same_email_resend_is_rate_limited(auth_client):
    from app.core.config import get_settings

    with patch.dict(os.environ, {"SMS_CODE_RESEND_INTERVAL_SECONDS": "60"}):
        try:
            get_settings.cache_clear()
            _send_email_code(auth_client, "alice@example.com", "register")

            response = auth_client.post(
                "/v1/auth/send-email-code",
                json={"email": "alice@example.com", "purpose": "register"},
            )
        finally:
            get_settings.cache_clear()

    _assert_error(response, 429, "VERIFICATION_CODE_RATE_LIMITED")


def test_send_email_code_hourly_email_limit(auth_client):
    with patch(
        "app.modules.auth.service.AuthService._ensure_code_resend_allowed",
        new_callable=AsyncMock,
    ):
        for _ in range(5):
            response = auth_client.post(
                "/v1/auth/send-email-code",
                json={"email": "alice@example.com", "purpose": "register"},
            )
            assert response.status_code == 200, response.text

        response = auth_client.post(
            "/v1/auth/send-email-code",
            json={"email": "alice@example.com", "purpose": "register"},
        )

    _assert_error(response, 429, "VERIFICATION_CODE_RATE_LIMITED")


def test_send_email_code_hourly_ip_limit(auth_client):
    for i in range(20):
        response = auth_client.post(
            "/v1/auth/send-email-code",
            json={"email": f"user{i}@example.com", "purpose": "register"},
            headers={"x-forwarded-for": "203.0.113.10"},
        )
        assert response.status_code == 200, response.text

    response = auth_client.post(
        "/v1/auth/send-email-code",
        json={"email": "overflow@example.com", "purpose": "register"},
        headers={"x-forwarded-for": "203.0.113.10"},
    )

    _assert_error(response, 429, "VERIFICATION_CODE_RATE_LIMITED")


def test_register_email_code_success(auth_client, auth_session_factory):
    with patch("app.modules.auth.service.generate_code", return_value="123456"):
        _send_email_code(auth_client, "alice@example.com", "register")

    response = auth_client.post(
        "/v1/auth/register-email-code",
        json={
            "email": "alice@example.com",
            "code": "123456",
            "password": "correct-password",
            "nickname": "Alice",
        },
    )

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["access_token"]
    assert data["refresh_token"]
    assert data["user"]["email"] == "alice@example.com"
    assert data["user"]["email_verified"] is True
    user = _run(_user_by_email(auth_session_factory, "alice@example.com"))
    assert user.email_verified is True
    assert _run(_login_log_count(auth_session_factory, "alice@example.com", "register_email_code", True)) == 1


def test_register_email_code_uses_admin_initial_credits_config(auth_client, auth_session_factory):
    _run(_set_account_creation_config(auth_session_factory, 37))

    data = _register_email(auth_client)
    user = _run(_user_by_email(auth_session_factory, data["user"]["email"]))
    wallet = _run(_wallet_by_user_id(auth_session_factory, user.id))
    transaction = _run(_latest_credit_transaction(auth_session_factory, user.id))

    assert wallet.balance == 37
    assert transaction.amount == 37
    assert transaction.balance_after == 37
    assert transaction.description == "New user initial credits"


def test_duplicate_email_register_fails(auth_client):
    _register_email(auth_client)

    with patch("app.modules.auth.service.generate_code", return_value="123456"):
        send_response = auth_client.post(
            "/v1/auth/send-email-code",
            json={"email": "alice@example.com", "purpose": "register"},
        )
    _assert_error(send_response, 409, "EMAIL_ALREADY_EXISTS")

    response = auth_client.post(
        "/v1/auth/register-email-code",
        json={
            "email": "alice@example.com",
            "code": "123456",
            "password": "correct-password",
        },
    )

    _assert_error(response, 409, "EMAIL_ALREADY_EXISTS")


def test_email_password_login_success(auth_client):
    _register_email(auth_client)

    response = auth_client.post(
        "/v1/auth/login-email",
        json={"email": "alice@example.com", "password": "correct-password"},
    )

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["access_token"]
    assert data["refresh_token"]
    assert data["user"]["email"] == "alice@example.com"


def test_email_password_login_unknown_email_fails(auth_client):
    response = auth_client.post(
        "/v1/auth/login-email-password",
        json={"email": "missing@example.com", "password": "correct-password"},
    )

    _assert_error(response, 401, "INVALID_CREDENTIALS")


def test_email_password_login_target_endpoint_success(auth_client):
    _register_email(auth_client)

    response = auth_client.post(
        "/v1/auth/login-email-password",
        json={"email": "alice@example.com", "password": "correct-password"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["data"]["user"]["email"] == "alice@example.com"


def test_email_code_login_success(auth_client, auth_session_factory):
    _register_email(auth_client)
    with patch("app.modules.auth.service.generate_code", return_value="654321"):
        _send_email_code(auth_client, "alice@example.com", "login")

    response = auth_client.post(
        "/v1/auth/login-email-code",
        json={"email": "alice@example.com", "code": "654321"},
    )

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["access_token"]
    assert data["user"]["email"] == "alice@example.com"
    assert _run(_login_log_count(auth_session_factory, "alice@example.com", "email_code", True)) == 1


def test_email_code_login_unknown_email_fails(auth_client):
    response = auth_client.post(
        "/v1/auth/login-email-code",
        json={"email": "missing@example.com", "code": "654321"},
    )

    _assert_error(response, 401, "INVALID_CREDENTIALS")


def test_email_code_login_does_not_auto_register(auth_client):
    response = auth_client.post(
        "/v1/auth/send-email-code",
        json={"email": "new@example.com", "purpose": "login"},
    )

    _assert_error(response, 401, "INVALID_CREDENTIALS")


def test_wrong_password_login_fails(auth_client):
    _register_email(auth_client)

    response = auth_client.post(
        "/v1/auth/login-email",
        json={"email": "alice@example.com", "password": "wrong-password"},
    )

    _assert_error(response, 401, "INVALID_CREDENTIALS")


def test_send_phone_code_disabled(auth_client):
    response = auth_client.post(
        "/v1/auth/send-phone-code",
        json={"phone": "13800138000", "purpose": "login"},
    )

    _assert_error(response, 410, "PHONE_AUTH_DISABLED")


def test_phone_code_login_disabled(auth_client):
    response = auth_client.post(
        "/v1/auth/login-phone",
        json={"phone": "13800138002", "code": "112233"},
    )

    _assert_error(response, 410, "PHONE_AUTH_DISABLED")


def test_refresh_token_success(auth_client):
    registered = _register_email(auth_client)

    response = auth_client.post(
        "/v1/auth/refresh",
        json={"refresh_token": registered["refresh_token"]},
    )

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["access_token"]
    assert data["refresh_token"]
    assert data["refresh_token"] != registered["refresh_token"]
    assert data["user"]["email"] == "alice@example.com"


def test_refresh_token_invalid_after_logout(auth_client):
    registered = _register_email(auth_client)

    logout_response = auth_client.post(
        "/v1/auth/logout",
        json={"refresh_token": registered["refresh_token"]},
    )
    assert logout_response.status_code == 200, logout_response.text

    refresh_response = auth_client.post(
        "/v1/auth/refresh",
        json={"refresh_token": registered["refresh_token"]},
    )

    _assert_error(refresh_response, 401, "USER_UNAUTHORIZED")


def test_banned_user_cannot_login(auth_client, auth_session_factory):
    _register_email(auth_client)
    user = _run(_user_by_email(auth_session_factory, "alice@example.com"))
    _run(_set_user_status(auth_session_factory, user.id, "banned"))

    response = auth_client.post(
        "/v1/auth/login-email",
        json={"email": "alice@example.com", "password": "correct-password"},
    )

    _assert_error(response, 403, "USER_BANNED")


def test_banned_user_cannot_create_task(auth_client, auth_session_factory):
    registered = _register_email(auth_client)
    user = _run(_user_by_email(auth_session_factory, "alice@example.com"))
    _run(_set_user_status(auth_session_factory, user.id, "banned"))

    response = auth_client.post(
        "/v1/jobs/text-to-image",
        headers={"Authorization": f"Bearer {registered['access_token']}"},
        json={"prompt": "a cat"},
    )

    _assert_error(response, 403, "USER_BANNED")


def test_unauthenticated_me_returns_401(auth_client):
    response = auth_client.get("/v1/me")

    _assert_error(response, 401, "USER_UNAUTHORIZED")


def test_user_token_cannot_access_admin_routes(auth_client):
    registered = _register_email(auth_client)

    response = auth_client.get(
        "/v1/admin/admin-users",
        headers={"Authorization": f"Bearer {registered['access_token']}"},
    )

    _assert_error(response, 401, "ADMIN_UNAUTHORIZED")
