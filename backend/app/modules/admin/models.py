import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Text, UniqueConstraint, func
from sqlalchemy import Index as SA_Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.enums import GUID


class AdminRole(Base):
    """Admin RBAC role."""

    __tablename__ = "admin_roles"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    role_permissions: Mapped[list["AdminRolePermission"]] = relationship(
        "AdminRolePermission", back_populates="role", cascade="all,delete-orphan",
    )
    users: Mapped[list["AdminUser"]] = relationship("AdminUser", back_populates="role")

    def __repr__(self) -> str:
        return f"<AdminRole {self.name}>"


class AdminPermission(Base):
    """Admin RBAC permission."""

    __tablename__ = "admin_permissions"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    module: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    __table_args__ = (
        SA_Index("idx_admin_permissions_module", "module"),
    )

    role_permissions: Mapped[list["AdminRolePermission"]] = relationship(
        "AdminRolePermission", back_populates="permission", cascade="all,delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<AdminPermission {self.code}>"


class AdminUser(Base):
    """Admin account separated from app users."""

    __tablename__ = "admin_users"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    nickname: Mapped[str | None] = mapped_column(Text, nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    role_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("admin_roles.id", ondelete="SET NULL"), nullable=True,
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default="active", server_default="active")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        SA_Index("idx_admin_users_role_id", "role_id"),
        SA_Index("idx_admin_users_status", "status"),
    )

    role: Mapped[AdminRole | None] = relationship("AdminRole", back_populates="users")
    audit_logs: Mapped[list["AdminAuditLog"]] = relationship(
        "AdminAuditLog", back_populates="admin_user",
    )

    def __repr__(self) -> str:
        return f"<AdminUser {self.email}>"


class AdminRolePermission(Base):
    """RBAC role-permission join table."""

    __tablename__ = "admin_role_permissions"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    role_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("admin_roles.id", ondelete="CASCADE"), nullable=False,
    )
    permission_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("admin_permissions.id", ondelete="CASCADE"), nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    __table_args__ = (
        UniqueConstraint(
            "role_id", "permission_id", name="admin_role_permissions_role_permission_unique",
        ),
        SA_Index("idx_admin_role_permissions_role_id", "role_id"),
        SA_Index("idx_admin_role_permissions_permission_id", "permission_id"),
    )

    role: Mapped[AdminRole] = relationship("AdminRole", back_populates="role_permissions")
    permission: Mapped[AdminPermission] = relationship(
        "AdminPermission", back_populates="role_permissions",
    )

    def __repr__(self) -> str:
        return f"<AdminRolePermission role={self.role_id} permission={self.permission_id}>"


class AdminAuditLog(Base):
    """Immutable admin operation audit log."""

    __tablename__ = "admin_audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    admin_user_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True,
    )
    action: Mapped[str] = mapped_column(Text, nullable=False)
    target_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    before_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    after_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    metadata_json: Mapped[dict | None] = mapped_column("metadata", JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    __table_args__ = (
        SA_Index("idx_admin_audit_logs_admin_user_id", "admin_user_id"),
        SA_Index("idx_admin_audit_logs_action", "action"),
        SA_Index("idx_admin_audit_logs_target", "target_type", "target_id"),
        SA_Index("idx_admin_audit_logs_created_at", "created_at"),
    )

    admin_user: Mapped[AdminUser | None] = relationship("AdminUser", back_populates="audit_logs")

    def __repr__(self) -> str:
        return f"<AdminAuditLog {self.action} admin={self.admin_user_id}>"


class AppConfig(Base):
    """Runtime app configuration managed by admins."""

    __tablename__ = "app_configs"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    config_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    config_value: Mapped[dict] = mapped_column(JSONB, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        SA_Index("idx_app_configs_updated_by", "updated_by"),
    )

    updater: Mapped[AdminUser | None] = relationship("AdminUser")

    def __repr__(self) -> str:
        return f"<AppConfig {self.config_key}>"


class StylePreset(Base):
    """Style preset exposed to app clients."""

    __tablename__ = "style_presets"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    prompt_suffix: Mapped[str | None] = mapped_column(Text, nullable=True)
    negative_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    cover_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        SA_Index("idx_style_presets_enabled", "enabled"),
        SA_Index("idx_style_presets_sort_order", "sort_order"),
    )

    def __repr__(self) -> str:
        return f"<StylePreset {self.key}>"


class AppAnnouncement(Base):
    """In-app announcement managed by admins."""

    __tablename__ = "app_announcements"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    platform: Mapped[str] = mapped_column(Text, nullable=False, default="all", server_default="all")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    display_type: Mapped[str] = mapped_column(Text, nullable=False, default="silent", server_default="silent")
    status: Mapped[str] = mapped_column(Text, nullable=False, default="published", server_default="published")
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    cover_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        SA_Index("idx_app_announcements_platform", "platform"),
        SA_Index("idx_app_announcements_enabled", "enabled"),
        SA_Index("idx_app_announcements_display_type", "display_type"),
        SA_Index("idx_app_announcements_status", "status"),
        SA_Index("idx_app_announcements_published_at", "published_at"),
        SA_Index("idx_app_announcements_priority", "priority"),
        SA_Index("idx_app_announcements_start_end", "start_at", "end_at"),
        SA_Index("idx_app_announcements_created_by", "created_by"),
    )

    creator: Mapped[AdminUser | None] = relationship("AdminUser")

    def __repr__(self) -> str:
        return f"<AppAnnouncement {self.title}>"


class AnnouncementRead(Base):
    """Per-user announcement read receipt."""

    __tablename__ = "announcement_reads"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    announcement_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("app_announcements.id", ondelete="CASCADE"), nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
    )
    read_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("announcement_id", "user_id", name="announcement_reads_announcement_user_unique"),
        SA_Index("idx_announcement_reads_user_id", "user_id"),
        SA_Index("idx_announcement_reads_announcement_id", "announcement_id"),
    )

    announcement: Mapped[AppAnnouncement] = relationship("AppAnnouncement")
    user: Mapped["User"] = relationship("User")

    def __repr__(self) -> str:
        return f"<AnnouncementRead announcement={self.announcement_id} user={self.user_id}>"


class UserBan(Base):
    """User ban record managed by admins."""

    __tablename__ = "user_bans"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    banned_by: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True,
    )
    banned_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    __table_args__ = (
        SA_Index("idx_user_bans_user_id", "user_id"),
        SA_Index("idx_user_bans_banned_by", "banned_by"),
        SA_Index("idx_user_bans_active", "active"),
        SA_Index("idx_user_bans_banned_until", "banned_until"),
    )

    user: Mapped["User"] = relationship("User")
    admin_user: Mapped[AdminUser | None] = relationship("AdminUser")

    def __repr__(self) -> str:
        return f"<UserBan user={self.user_id} active={self.active}>"
