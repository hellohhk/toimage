import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Text, Integer, DateTime, BigInteger, JSON
from sqlalchemy import ForeignKey, CheckConstraint
from sqlalchemy import Index as SA_Index
from sqlalchemy import func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.enums import GUID, AssetRoleEnum, JobStatusEnum, JobTypeEnum


class Job(Base):
    """Image generation / editing job."""

    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
    )
    type: Mapped[str] = mapped_column(JobTypeEnum, nullable=False)
    status: Mapped[str] = mapped_column(
        JobStatusEnum, nullable=False, default="pending",
    )
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    negative_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    model_name: Mapped[str] = mapped_column(Text, nullable=False, default="gpt-image-2")
    aspect_ratio: Mapped[str | None] = mapped_column(Text, nullable=True, default="1:1")
    image_size: Mapped[str | None] = mapped_column(Text, nullable=True, default="1024x1024")
    quality: Mapped[str | None] = mapped_column(Text, nullable=True, default="high")
    output_format: Mapped[str | None] = mapped_column(Text, nullable=True, default="png")
    result_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    credits_cost: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    subscription_quota_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    credits_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    openai_request_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    openai_usage: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    extra_metadata: Mapped[dict | None] = mapped_column("metadata", JSON, nullable=True)
    queued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint("result_count >= 1", name="jobs_result_count_valid"),
        CheckConstraint("credits_cost >= 0", name="jobs_credits_cost_valid"),
        SA_Index("idx_jobs_user_id", "user_id"),
        SA_Index("idx_jobs_status", "status"),
        SA_Index("idx_jobs_type", "type"),
        SA_Index("idx_jobs_created_at", "created_at"),
    )

    user: Mapped["User"] = relationship("User", back_populates="jobs")
    job_assets: Mapped[list["JobAsset"]] = relationship(
        "JobAsset", back_populates="job", cascade="all,delete-orphan",
    )
    events: Mapped[list["JobEvent"]] = relationship(
        "JobEvent", back_populates="job", cascade="all,delete-orphan",
        order_by="JobEvent.created_at",
    )

    def __repr__(self) -> str:
        return f"<Job {self.id} type={self.type} status={self.status}>"


class JobAsset(Base):
    """Join table: job <-> asset with role annotation."""

    __tablename__ = "job_assets"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False,
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("assets.id", ondelete="CASCADE"), nullable=False,
    )
    role: Mapped[str] = mapped_column(AssetRoleEnum, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    __table_args__ = (
        SA_Index("idx_job_assets_job_id", "job_id"),
        SA_Index("idx_job_assets_asset_id", "asset_id"),
    )

    job: Mapped["Job"] = relationship("Job", back_populates="job_assets")
    asset: Mapped["Asset"] = relationship("Asset", back_populates="job_assets")

    def __repr__(self) -> str:
        return f"<JobAsset job={self.job_id} asset={self.asset_id} role={self.role}>"


class JobEvent(Base):
    """Immutable event log for job lifecycle tracking."""

    __tablename__ = "job_events"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False,
    )
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    __table_args__ = (
        SA_Index("idx_job_events_job_id", "job_id"),
    )

    job: Mapped["Job"] = relationship("Job", back_populates="events")

    def __repr__(self) -> str:
        return f"<JobEvent {self.job_id} {self.event_type}>"
