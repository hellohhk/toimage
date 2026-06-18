"""adjust auth email constraints

Revision ID: 007_auth_email_constraints
Revises: 006_user_auth_tables
Create Date: 2026-06-18

"""
from typing import Sequence, Union

from alembic import op

revision: str = "007_auth_email_constraints"
down_revision: Union[str, None] = "006_user_auth_tables"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_NEW_LOGIN_TYPES = (
    "register_email_code",
    "email_password",
    "email_code",
    "refresh_token",
    "reset_password",
    "phone_code",
)
_OLD_LOGIN_TYPES = ("email_password", "phone_code", "refresh_token")
_NEW_VERIFICATION_PURPOSES = ("register", "login", "reset_password")
_OLD_VERIFICATION_PURPOSES = ("login", "register", "bind_phone", "reset_password")


def _quoted_values(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM users WHERE email IS NULL) THEN
                ALTER TABLE users ALTER COLUMN email SET NOT NULL;
            END IF;

            IF NOT EXISTS (SELECT 1 FROM users WHERE password_hash IS NULL) THEN
                ALTER TABLE users ALTER COLUMN password_hash SET NOT NULL;
            END IF;
        END $$
        """
    )

    op.execute(
        "COMMENT ON COLUMN users.phone IS "
        "'Deprecated compatibility field retained for historical phone accounts only'"
    )
    op.execute(
        "COMMENT ON COLUMN users.phone_verified IS "
        "'Deprecated compatibility field retained for historical phone accounts only'"
    )

    op.execute("ALTER TABLE login_logs DROP CONSTRAINT IF EXISTS ck_login_logs_login_type")
    op.execute(
        "ALTER TABLE login_logs "
        "ADD CONSTRAINT ck_login_logs_login_type "
        f"CHECK (login_type IN ({_quoted_values(_NEW_LOGIN_TYPES)})) NOT VALID"
    )

    op.execute("ALTER TABLE verification_codes DROP CONSTRAINT IF EXISTS ck_verification_codes_purpose")
    op.execute(
        "ALTER TABLE verification_codes "
        "ADD CONSTRAINT ck_verification_codes_purpose "
        f"CHECK (purpose IN ({_quoted_values(_NEW_VERIFICATION_PURPOSES)})) NOT VALID"
    )

    op.execute("CREATE INDEX IF NOT EXISTS idx_verification_codes_target ON verification_codes (target)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_verification_codes_target_type ON verification_codes (target_type)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_verification_codes_purpose ON verification_codes (purpose)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_verification_codes_created_at ON verification_codes (created_at)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_verification_codes_expires_at ON verification_codes (expires_at)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_verification_codes_expires_at")
    op.execute("DROP INDEX IF EXISTS idx_verification_codes_created_at")
    op.execute("DROP INDEX IF EXISTS idx_verification_codes_purpose")
    op.execute("DROP INDEX IF EXISTS idx_verification_codes_target_type")
    op.execute("DROP INDEX IF EXISTS idx_verification_codes_target")

    op.execute("ALTER TABLE verification_codes DROP CONSTRAINT IF EXISTS ck_verification_codes_purpose")
    op.execute(
        "ALTER TABLE verification_codes "
        "ADD CONSTRAINT ck_verification_codes_purpose "
        f"CHECK (purpose IN ({_quoted_values(_OLD_VERIFICATION_PURPOSES)})) NOT VALID"
    )

    op.execute("ALTER TABLE login_logs DROP CONSTRAINT IF EXISTS ck_login_logs_login_type")
    op.execute(
        "ALTER TABLE login_logs "
        "ADD CONSTRAINT ck_login_logs_login_type "
        f"CHECK (login_type IN ({_quoted_values(_OLD_LOGIN_TYPES)})) NOT VALID"
    )

    op.execute("COMMENT ON COLUMN users.phone IS NULL")
    op.execute("COMMENT ON COLUMN users.phone_verified IS NULL")
    op.execute("ALTER TABLE users ALTER COLUMN password_hash DROP NOT NULL")
    op.execute("ALTER TABLE users ALTER COLUMN email DROP NOT NULL")