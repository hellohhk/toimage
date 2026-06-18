from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Text, Integer, DateTime, BigInteger
from sqlalchemy import ForeignKey, CheckConstraint
from sqlalchemy import Index as SA_Index
from sqlalchemy import func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.enums import GUID, AssetTypeEnum
from app.modules.admin.models import AdminUser


class Asset(Base):
    """Uploaded or generated image asset stored in R2."""

    __tablename__ = "assets"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
    )
    type: Mapped[str] = mapped_column(AssetTypeEnum, nullable=False)
    storage_bucket: Mapped[str] = mapped_column(Text, nullable=False)
    storage_key: Mapped[str] = mapped_column(Text, nullable=False)
    public_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    mime_type: Mapped[str] = mapped_column(Text, nullable=False)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    file_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    checksum: Mapped[str | None] = mapped_column(Text, nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_by: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True,
    )
    delete_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    __table_args__ = (
        CheckConstraint("width IS NULL OR width > 0", name="assets_width_valid"),
        CheckConstraint("height IS NULL OR height > 0", name="assets_height_valid"),
        SA_Index("idx_assets_user_id", "user_id"),
        SA_Index("idx_assets_type", "type"),
        SA_Index("idx_assets_deleted_at", "deleted_at"),
        SA_Index("idx_assets_deleted_by", "deleted_by"),
    )

    user: Mapped["User"] = relationship("User", back_populates="assets")
    job_assets: Mapped[list["JobAsset"]] = relationship(
        "JobAsset", back_populates="asset", cascade="all,delete-orphan",
    )
    deleted_by_admin: Mapped[AdminUser | None] = relationship("AdminUser")

    def __repr__(self) -> str:
        return f"<Asset {self.id} type={self.type} url={self.public_url}>"
