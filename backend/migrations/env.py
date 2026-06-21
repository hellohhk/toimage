"""Alembic migration environment."""
from logging.config import fileConfig

from sqlalchemy import engine_from_config
from sqlalchemy import pool
from sqlalchemy import text

from alembic import context

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import Base
from app.core.config import get_settings

# Import all models so Alembic's autogenerate sees them
from app.modules.users.models import LoginLog, RefreshToken, User, VerificationCode
from app.modules.jobs.models import Job, JobAsset, JobEvent
from app.modules.assets.models import Asset
from app.modules.billing.models import CreditWallet, CreditTransaction, Subscription, Product
from app.modules.payments.models import Payment
from app.modules.redeem_codes.models import RedeemCode
from app.modules.admin.models import (
    AdminAuditLog,
    AdminPermission,
    AdminRole,
    AdminRolePermission,
    AdminUser,
    AppAnnouncement,
    AppConfig,
    StylePreset,
    UserBan,
)

config = context.config

settings = get_settings()
config.set_main_option(
    "sqlalchemy.url",
    settings.database_url.replace("postgresql+asyncpg://", "postgresql://", 1),
)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def ensure_alembic_version_column_capacity(connection) -> None:
    """Allow project revision ids longer than Alembic's historical default."""
    connection.execute(
        text(
            "ALTER TABLE IF EXISTS alembic_version "
            "ALTER COLUMN version_num TYPE VARCHAR(255)",
        ),
    )


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        with connection.begin():
            ensure_alembic_version_column_capacity(connection)
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
