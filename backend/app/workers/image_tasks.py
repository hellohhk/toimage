"""
Celery tasks for AI image generation.

Each task:
  1. Loads its job from PostgreSQL (blocking sync session)
  2. Validates input assets
  3. Calls OpenAIImageClient
  4. Uploads results to R2
  5. Persists result assets
  6. Marks job succeeded or failed+refunded

Idempotency: before every step that could be retried, the task checks
whether the job is already in a terminal state.  If it is, the step is
skipped so retries cannot cause duplicate charges or duplicate DB entries.

Logging: all worker logs include job_id for correlation.
"""

from __future__ import annotations

import time
import tempfile
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image
from billiard.exceptions import SoftTimeLimitExceeded, TimeLimitExceeded
from celery import Task
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.workers.celery_app import celery_app
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.exceptions import AppException
from app.core.logging import get_logger
from app.modules.jobs.models import Job, JobAsset, JobEvent
from app.modules.jobs.image_validation import validate_brush_mask_pair
from app.modules.assets.models import Asset
from app.modules.billing.models import CreditWallet, Subscription
from app.modules.feature_credit_config import feature_key_for_job_type
from app.modules.ai.grsai_client import BACKUP_PROVIDER, GrsaiImageBackupClient, should_failover
from app.modules.ai.openai_client import OpenAIImageClient, ImageResult
from app.utils.r2_storage import r2_storage

settings = get_settings()

STALE_PENDING_QUEUED_AFTER = timedelta(minutes=30)
STALE_PROCESSING_AFTER = timedelta(hours=2)
STALE_JOB_BATCH_SIZE = 100
STALE_JOB_ERROR_CODE = "JOB_STALE_TIMEOUT"
STALE_JOB_ERROR_MESSAGE = "任务长时间未完成，系统已自动失败并退回消耗。"
JOB_NOT_READY = "JOB_NOT_READY"
JOB_NOT_READY_MESSAGE = "Job is not visible to the worker yet; retrying"
JOB_TASK_TIMEOUT = "JOB_TASK_TIMEOUT"
JOB_TASK_TIMEOUT_MESSAGE = "Image generation task exceeded the worker time limit"

EDIT_IMAGE_BRUSH_PROMPT_TEMPLATE = (
    "Only edit the masked transparent area. Keep all unmasked areas unchanged, "
    "including composition, lighting, background, colors, camera angle, people, objects, and details. "
    "User instruction: {user_prompt}"
)


class JobNotReadyError(RuntimeError):
    code = JOB_NOT_READY
    message = JOB_NOT_READY_MESSAGE

    def __init__(self, job_id: str) -> None:
        super().__init__(f"{JOB_NOT_READY_MESSAGE}: {job_id}")

# ─── Per-task logger factory ─────────────────────────────────────────────────────
#
# We do NOT use logging.getLogger(__name__) here.  Instead each task function
# creates a logger bound to its job_id so every log line is automatically
# tagged for correlation in log aggregation systems (e.g. Datadog, ELK).
#

def _task_logger(job_id: str) -> Any:
    return get_logger("worker", job_id=job_id)


def _task_error_code(exc: Exception, fallback: str) -> str:
    if isinstance(exc, (SoftTimeLimitExceeded, TimeLimitExceeded)):
        return JOB_TASK_TIMEOUT
    if isinstance(exc, AppException):
        return exc.code
    code = getattr(exc, "code", None)
    return code if isinstance(code, str) and code else fallback


def _task_error_message(exc: Exception) -> str:
    if isinstance(exc, (SoftTimeLimitExceeded, TimeLimitExceeded)):
        return JOB_TASK_TIMEOUT_MESSAGE
    if isinstance(exc, AppException):
        return exc.message
    message = getattr(exc, "message", None)
    return message if isinstance(message, str) and message else str(exc)


# ─── Helpers ───────────────────────────────────────────────────────────────────

def _now() -> datetime:
    return datetime.now(timezone.utc)


def _get_sync_session() -> Session:
    """Create a new blocking sync DB session for this task invocation."""
    return SessionLocal()


def _commit(session: Session, session_kw: str = "commit") -> None:
    """Commit or rollback a session depending on context."""
    try:
        if session_kw == "commit":
            session.commit()
        else:
            session.rollback()
    except Exception:
        session.rollback()
        raise


def _load_job(session: Session, job_id: str) -> Job | None:
    stmt = select(Job).where(Job.id == job_id)
    result = session.execute(stmt)
    return result.scalar_one_or_none()


def _load_job_assets(session: Session, job_id: str) -> list[JobAsset]:
    stmt = (
        select(JobAsset)
        .where(JobAsset.job_id == job_id)
        .order_by(JobAsset.sort_order)
    )
    result = session.execute(stmt)
    return list(result.scalars().all())


def _log_event(
    session: Session,
    job_id: str,
    event_type: str,
    message: str | None = None,
    payload: dict | None = None,
) -> JobEvent:
    event = JobEvent(
        job_id=job_id,
        event_type=event_type,
        message=message,
        payload=payload,
    )
    session.add(event)
    session.flush()
    return event


def _model_call_payload(
    *,
    method: str,
    model: str | None,
    image_size: str | None,
    quality: str | None,
    result_count: int | None,
    provider: str | None = None,
    elapsed_ms: float | None = None,
    images_count: int | None = None,
    request_id: str | None = None,
    error_code: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "method": method,
        "model": model,
        "image_size": image_size,
        "quality": quality,
        "result_count": result_count,
    }
    if provider is not None:
        payload["provider"] = provider
    if elapsed_ms is not None:
        payload["elapsed_ms"] = round(elapsed_ms, 1)
    if images_count is not None:
        payload["images_count"] = images_count
    if request_id is not None:
        payload["request_id"] = request_id
    if error_code is not None:
        payload["error_code"] = error_code
    return payload


def _record_model_call_failed(
    session: Session,
    job_id: str,
    exc: Exception,
    payload: dict[str, Any],
) -> None:
    failed_payload = dict(payload)
    failed_payload["error_code"] = _task_error_code(exc, "MODEL_CALL_FAILED")
    _log_event(
        session,
        job_id,
        "model_call_failed",
        _task_error_message(exc),
        failed_payload,
    )
    _commit(session)


def _prompt_with_negative(prompt: str, negative_prompt: str | None = None) -> str:
    if negative_prompt:
        return f"{prompt}\n\nAvoid: {negative_prompt}"
    return prompt


def _backup_aspect_ratio(image_size: str | None, aspect_ratio: str | None) -> str:
    return image_size or aspect_ratio or "1024x1024"


def _load_backup_client_or_skip(
    session: Session,
    job_id: str,
    primary_error: Exception,
    log: Any,
) -> GrsaiImageBackupClient | None:
    try:
        return GrsaiImageBackupClient()
    except Exception as exc:
        log.info(
            "image_generation_failover_skipped",
            provider=BACKUP_PROVIDER,
            primary_failed_reason=_task_error_message(primary_error),
            backup_skip_reason=_task_error_message(exc),
            backup_error_code=_task_error_code(exc, "BACKUP_IMAGE_MODEL_UNAVAILABLE"),
        )
        _log_event(
            session,
            job_id,
            "model_failover_skipped",
            "Backup image model is not available",
            {
                "provider": BACKUP_PROVIDER,
                "primary_failed_reason": _task_error_message(primary_error),
                "backup_error_code": _task_error_code(exc, "BACKUP_IMAGE_MODEL_UNAVAILABLE"),
                "backup_error_message": _task_error_message(exc),
            },
        )
        _commit(session)
        return None


def _try_backup_generation(
    *,
    session: Session,
    job_id: str,
    log: Any,
    primary_error: Exception,
    backup_method: str,
    prompt: str,
    negative_prompt: str | None,
    image_paths: list[str | Path] | None,
    image_size: str | None,
    aspect_ratio: str | None,
    quality: str | None,
    result_count: int,
) -> ImageResult | None:
    primary_failed_reason = _task_error_message(primary_error)
    if not should_failover(primary_error):
        log.info(
            "image_generation_failover_not_retryable",
            provider=BACKUP_PROVIDER,
            primary_failed_reason=primary_failed_reason,
        )
        _log_event(
            session,
            job_id,
            "model_failover_not_retryable",
            primary_failed_reason,
            {
                "provider": BACKUP_PROVIDER,
                "primary_error_code": _task_error_code(primary_error, "MODEL_CALL_FAILED"),
            },
        )
        _commit(session)
        return None

    backup_client = _load_backup_client_or_skip(session, job_id, primary_error, log)
    if backup_client is None:
        return None

    backup_aspect_ratio = _backup_aspect_ratio(image_size, aspect_ratio)
    backup_payload = _model_call_payload(
        method=backup_method,
        model=backup_client.model,
        image_size=backup_aspect_ratio,
        quality=quality,
        result_count=result_count,
        provider=BACKUP_PROVIDER,
    )
    log.info(
        "image_generation_failover_started",
        provider=BACKUP_PROVIDER,
        primary_failed_reason=primary_failed_reason,
        backup_model=backup_client.model,
    )
    _log_event(
        session,
        job_id,
        "model_failover_started",
        "Calling backup image model",
        {
            **backup_payload,
            "fallback_used": True,
            "primary_failed_reason": primary_failed_reason,
        },
    )

    try:
        result = backup_client.generate(
            prompt=_prompt_with_negative(prompt, negative_prompt),
            image_paths=image_paths,
            aspect_ratio=backup_aspect_ratio,
            result_count=result_count,
        )
    except Exception as backup_error:
        failed_payload = {
            **backup_payload,
            "fallback_used": True,
            "primary_failed_reason": primary_failed_reason,
        }
        _record_model_call_failed(session, job_id, backup_error, failed_payload)
        log.error(
            "image_generation_failover_failed",
            provider=BACKUP_PROVIDER,
            primary_failed_reason=primary_failed_reason,
            backup_failed_reason=_task_error_message(backup_error),
            backup_error_code=_task_error_code(backup_error, "BACKUP_MODEL_CALL_FAILED"),
        )
        raise

    log.info(
        "image_generation_failover_succeeded",
        provider=BACKUP_PROVIDER,
        images_count=len(result.images),
        elapsed_ms=round(result.elapsed_ms, 1),
        backup_task_id=result.request_id,
    )
    _log_event(
        session,
        job_id,
        "model_failover_succeeded",
        f"Backup provider received {len(result.images)} images",
        {
            **backup_payload,
            "fallback_used": True,
            "primary_failed_reason": primary_failed_reason,
            "elapsed_ms": round(result.elapsed_ms, 1),
            "images_count": len(result.images),
            "request_id": result.request_id,
        },
    )
    return result


def _set_status(
    session: Session,
    job: Job,
    status: str,
    error_code: str | None = None,
    error_message: str | None = None,
    openai_request_id: str | None = None,
    openai_usage: dict | None = None,
) -> Job:
    job.status = status
    now = _now()
    if status == "queued":
        job.queued_at = now
    elif status == "processing":
        job.started_at = now
    elif status in ("succeeded", "failed", "canceled", "refunded"):
        job.finished_at = now
    if error_code is not None:
        job.error_code = error_code
    if error_message is not None:
        job.error_message = error_message
    if openai_request_id is not None:
        job.openai_request_id = openai_request_id
    if openai_usage is not None:
        job.openai_usage = openai_usage
    session.flush()
    session.refresh(job)
    return job


def _is_terminal(job: Job | None) -> bool:
    if job is None:
        return True
    return job.status in ("succeeded", "failed", "canceled", "refunded")


def _reload_job_if_active(session: Session, job_id: str, log: Any) -> Job | None:
    """Reload the job before writing outputs; skip if another process made it terminal."""
    session.expire_all()
    job = _load_job(session, job_id)
    if _is_terminal(job):
        log.info("job_became_terminal_before_write", status=job.status if job else None)
        return None
    return job


def _retry_job_not_ready(task: Task, job_id: str, log: Any) -> None:
    retries = int(getattr(task.request, "retries", 0) or 0)
    countdown = min(2 ** retries, 30)
    log.warning(
        "job_not_found_retrying",
        retries=retries,
        countdown=countdown,
        error_code=JOB_NOT_READY,
    )
    raise task.retry(
        exc=JobNotReadyError(job_id),
        countdown=countdown,
        max_retries=5,
    )


def _mark_processing_and_commit(
    session: Session,
    job: Job,
    job_id: str,
    log: Any,
    *,
    event_message: str,
) -> Job | None:
    _log_event(session, job_id, "worker_started", event_message)
    _set_status(session, job, "processing")
    user_id = str(job.user_id)
    _commit(session)
    log.info("job_processing", user_id=user_id)
    return _reload_job_if_active(session, job_id, log)


def _refund_sync(
    session: Session,
    job: Job,
    log: Any | None = None,
) -> None:
    """
    Sync refund — restores subscription quota and credit balance.
    Idempotent: only refunds amounts that were actually deducted (> 0).
    """
    total = job.subscription_quota_used + job.credits_used
    if total == 0:
        return

    metadata = dict(job.extra_metadata) if isinstance(job.extra_metadata, dict) else {}
    if metadata.get("refunded") is True:
        return

    log = log or _task_logger(str(job.id))
    log.info(
        "job_refund_start",
        credits=job.credits_used,
        subscription_quota=job.subscription_quota_used,
        total=total,
    )

    if job.subscription_quota_used > 0:
        stmt = (
            select(Subscription)
            .where(
                Subscription.user_id == job.user_id,
                Subscription.status.in_(["active", "grace_period"]),
            )
            .order_by(Subscription.current_period_end.desc())
            .limit(1)
        )
        result = session.execute(stmt)
        sub = result.scalar_one_or_none()
        if sub is not None:
            sub.used_quota = max(0, sub.used_quota - job.subscription_quota_used)

    if job.credits_used > 0:
        stmt = select(CreditWallet).where(CreditWallet.user_id == job.user_id)
        result = session.execute(stmt)
        wallet = result.scalar_one_or_none()
        if wallet is not None:
            wallet.balance += job.credits_used
            metadata = job.extra_metadata if isinstance(job.extra_metadata, dict) else {}
            feature_key = metadata.get("feature_key")
            if not isinstance(feature_key, str) or not feature_key:
                try:
                    feature_key = feature_key_for_job_type(job.type)
                except ValueError:
                    feature_key = None
            tx = _create_sync_transaction(
                session,
                user_id=job.user_id,
                wallet_id=wallet.id,
                tx_type="refund",
                amount=job.credits_used,
                balance_after=wallet.balance,
                related_job_id=job.id,
                feature_key=feature_key,
                credit_cost=job.credits_used,
                description=f"生图失败退还 {job.credits_used} 积分",
            )
            session.add(tx)

    metadata.update({
        "refunded": True,
        "refunded_at": _now().isoformat(),
        "refund_reason": "Worker marked job failed",
    })
    job.extra_metadata = metadata
    session.flush()
    log.info("job_refund_complete", total=total)


def _create_sync_transaction(
    session: Session,
    user_id: Any,
    wallet_id: Any,
    tx_type: str,
    amount: int,
    balance_after: int,
    related_job_id: Any = None,
    related_payment_id: Any = None,
    feature_key: str | None = None,
    credit_cost: int | None = None,
    description: str | None = None,
):
    from app.modules.billing.models import CreditTransaction
    return CreditTransaction(
        user_id=user_id,
        wallet_id=wallet_id,
        type=tx_type,
        amount=amount,
        balance_after=balance_after,
        related_job_id=related_job_id,
        related_payment_id=related_payment_id,
        feature_key=feature_key,
        credit_cost=credit_cost,
        description=description,
    )


def _download_asset_bytes(storage_key: str, log: Any) -> bytes:
    """Download an asset's raw bytes from R2."""
    start = time.perf_counter()
    data = r2_storage.download_bytes(storage_key)
    elapsed_ms = (time.perf_counter() - start) * 1000
    log.info(
        "r2_download",
        operation="download_bytes",
        storage_key=storage_key,
        size_bytes=len(data),
        elapsed_ms=round(elapsed_ms, 1),
    )
    return data


def _get_image_dimensions(data: bytes) -> tuple[int, int]:
    """Return (width, height) of an image given raw bytes."""
    img = Image.open(BytesIO(data))
    return img.size  # (width, height)


# ─── Base task class ─────────────────────────────────────────────────────────────

class ImageTask(Task):
    """
    Base Celery task class for image generation.

    Provides:
      - Automatic sync DB session per task
      - Idempotent failure handling (never double-refund)
      - Structured error logging with job events
    """

    autoretry_for: tuple[type[Exception], ...] = ()
    retry_backoff = False
    retry_backoff_max = 0
    max_retries = 0
    acks_late = True
    reject_on_worker_lost = True

    def on_failure(
        self, exc: Exception, task_id: str, args: tuple, kwargs: dict, einfo: Any,
    ) -> None:
        job_id = kwargs.get("job_id") or (args[0] if args else None)
        log = _task_logger(job_id or task_id)
        log.error(
            "task_failed",
            task_id=task_id,
            retries=self.request.retries,
            error_type=type(exc).__name__,
            error_message=str(exc),
        )
        if job_id:
            _mark_job_failed_sync(
                job_id,
                error_code=_task_error_code(exc, "WORKER_TASK_FAILED"),
                error_message=_task_error_message(exc),
            )

    def on_retry(
        self, exc: Exception, task_id: str, args: tuple, kwargs: dict, einfo: Any,
    ) -> None:
        job_id = kwargs.get("job_id") or (args[0] if args else None)
        log = _task_logger(job_id or task_id)
        log.warning(
            "task_retrying",
            task_id=task_id,
            retries=self.request.retries,
            error_type=type(exc).__name__,
            error_message=str(exc),
        )
        if job_id:
            _record_worker_retry_sync(
                job_id,
                error_code=_task_error_code(exc, "WORKER_TASK_RETRYING"),
                error_message=_task_error_message(exc),
            )


# ─── Internal helpers (called from tasks) ─────────────────────────────────────

def _record_worker_retry_sync(job_id: str, error_code: str, error_message: str) -> None:
    """Record retry intent only; terminal failure/refund is handled by on_failure."""
    log = _task_logger(job_id)
    session = _get_sync_session()
    try:
        job = _load_job(session, job_id)
        if _is_terminal(job):
            log.debug(
                "retry_job_already_terminal",
                status=job.status if job else None,
            )
            return
        _log_event(
            session,
            job_id,
            "worker_retrying",
            error_message,
            {"error_code": error_code},
        )
        _commit(session)
    except Exception:
        _commit(session, "rollback")
        raise
    finally:
        session.close()


def _mark_job_failed_sync(job_id: str, error_code: str, error_message: str) -> None:
    """Mark job failed and refund when Celery reports terminal task failure."""
    log = _task_logger(job_id)
    session = _get_sync_session()
    try:
        job = _load_job(session, job_id)
        if _is_terminal(job):
            log.debug(
                "job_already_terminal",
                status=job.status if job else None,
            )
            return
        _log_event(session, job_id, "worker_failure", error_message, {"error_code": error_code})
        _refund_sync(session, job, log)
        _set_status(session, job, "failed", error_code=error_code, error_message=error_message)
        _log_event(session, job_id, "worker_refunded", "Refund applied by worker failure hook")
        _commit(session)
    except Exception:
        _commit(session, "rollback")
        raise
    finally:
        session.close()


def _upload_result_images(
    session: Session,
    job: Job,
    result: ImageResult,
    log: Any,
    *,
    role: str = "output",
) -> list[Asset]:
    """
    Upload generated images to R2 and create Asset records.

    Returns a list of created Asset objects (not flushed — caller flushes).
    """
    mime_from_format = {"png": "image/png", "jpeg": "image/jpeg", "jpg": "image/jpeg", "webp": "image/webp"}
    created = []

    for i, img_data in enumerate(result.images):
        raw_bytes: bytes = img_data["bytes"]
        mime_type: str = img_data.get("mime_type", "image/png")
        fmt = next((f for f, m in mime_from_format.items() if m == mime_type), "png")

        storage_key = r2_storage.generate_result_key(
            str(job.user_id),
            str(job.id),
            i,
            fmt=fmt,
        )

        try:
            start = time.perf_counter()
            public_url = r2_storage.upload_bytes(raw_bytes, storage_key, mime_type)
            elapsed_ms = (time.perf_counter() - start) * 1000
            log.info(
                "r2_upload",
                operation="upload_bytes",
                image_index=i,
                storage_key=storage_key,
                size_bytes=len(raw_bytes),
                elapsed_ms=round(elapsed_ms, 1),
            )
        except Exception as exc:
            log.error(
                "r2_upload_failed",
                image_index=i,
                storage_key=storage_key,
                error_type=type(exc).__name__,
            )
            raise

        asset = Asset(
            user_id=job.user_id,
            type="result",
            storage_bucket=settings.r2_bucket,
            storage_key=storage_key,
            public_url=public_url,
            mime_type=mime_type,
            width=None,
            height=None,
            file_size=len(raw_bytes),
            checksum=None,
        )
        session.add(asset)
        session.flush()
        session.refresh(asset)

        job_asset = JobAsset(
            job_id=job.id,
            asset_id=asset.id,
            role=role,
            sort_order=i,
        )
        session.add(job_asset)
        session.flush()
        created.append(asset)

    return created


# ─── Celery task definitions ────────────────────────────────────────────────────

@celery_app.task(name="app.workers.image_tasks.expire_due_subscriptions_task")
def expire_due_subscriptions_task() -> dict[str, int]:
    """Mark active subscriptions as expired after their period ends."""
    session = _get_sync_session()
    now = _now()
    try:
        result = session.execute(
            select(Subscription).where(
                Subscription.status.in_(["active", "grace_period"]),
                Subscription.current_period_end <= now,
            )
        )
        subscriptions = list(result.scalars().all())
        for subscription in subscriptions:
            subscription.status = "expired"
        expired_count = len(subscriptions)
        session.commit()
        get_logger("worker").info("subscriptions_expired", count=expired_count)
        return {"expired": expired_count}
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@celery_app.task(name="app.workers.image_tasks.reconcile_stale_jobs_task")
def reconcile_stale_jobs_task() -> dict[str, int]:
    """Fail and refund image jobs that stayed non-terminal for too long."""
    log = get_logger("worker")
    session = _get_sync_session()
    now = _now()
    pending_queued_cutoff = now - STALE_PENDING_QUEUED_AFTER
    processing_cutoff = now - STALE_PROCESSING_AFTER
    failed = 0
    refunded = 0

    try:
        result = session.execute(
            select(Job)
            .where(
                or_(
                    and_(Job.status == "pending", Job.created_at <= pending_queued_cutoff),
                    and_(
                        Job.status == "queued",
                        or_(
                            and_(Job.queued_at.is_not(None), Job.queued_at <= pending_queued_cutoff),
                            and_(Job.queued_at.is_(None), Job.created_at <= pending_queued_cutoff),
                        ),
                    ),
                    and_(
                        Job.status == "processing",
                        or_(
                            and_(Job.started_at.is_not(None), Job.started_at <= processing_cutoff),
                            and_(Job.started_at.is_(None), Job.created_at <= processing_cutoff),
                        ),
                    ),
                )
            )
            .order_by(Job.created_at.asc())
            .with_for_update(skip_locked=True)
            .limit(STALE_JOB_BATCH_SIZE)
        )
        jobs = list(result.scalars().all())

        for job in jobs:
            if _is_terminal(job):
                continue
            previous_status = job.status
            stale_since = job.started_at if previous_status == "processing" else job.queued_at or job.created_at
            was_billable = (job.subscription_quota_used + job.credits_used) > 0

            _log_event(
                session,
                str(job.id),
                "job_stale_timeout",
                STALE_JOB_ERROR_MESSAGE,
                {
                    "previous_status": previous_status,
                    "stale_since": stale_since.isoformat() if stale_since else None,
                    "pending_queued_timeout_seconds": int(STALE_PENDING_QUEUED_AFTER.total_seconds()),
                    "processing_timeout_seconds": int(STALE_PROCESSING_AFTER.total_seconds()),
                },
            )
            _refund_sync(session, job, log)
            _set_status(
                session,
                job,
                "failed",
                error_code=STALE_JOB_ERROR_CODE,
                error_message=STALE_JOB_ERROR_MESSAGE,
            )
            failed += 1
            if was_billable:
                refunded += 1

        session.commit()
        log.info("stale_jobs_reconciled", failed=failed, refunded=refunded)
        return {"failed": failed, "refunded": refunded}
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@celery_app.task(
    bind=True,
    base=ImageTask,
    name="app.workers.image_tasks.text_to_image_task",
    queue="image_generation",
)
def text_to_image_task(self, job_id: str, **kwargs: Any) -> dict:
    """
    Generate images from a text prompt.

    Expected kwargs from the API layer:
      prompt, negative_prompt, aspect_ratio, image_size, quality,
      output_format, result_count, style_preset
    """
    log = _task_logger(job_id)
    log.info("task_started", task_type="text_to_image", kwargs_keys=list(kwargs.keys()))

    session = _get_sync_session()
    try:
        job = _load_job(session, job_id)
        if job is None:
            _retry_job_not_ready(self, job_id, log)
        if _is_terminal(job):
            log.info("job_already_terminal", status=job.status)
            return {"job_id": job_id, "status": job.status}

        # 1. Transition to processing
        job = _mark_processing_and_commit(
            session,
            job,
            job_id,
            log,
            event_message="text_to_image task started",
        )
        if job is None:
            return {"job_id": job_id, "status": "terminal_skip"}

        r2_storage.validate_config()

        # 2. Call OpenAI
        client = OpenAIImageClient()
        image_size = kwargs.get("image_size", job.image_size or "1024x1024")
        quality = kwargs.get("quality", job.quality or "high")
        result_count = kwargs.get("result_count", job.result_count or 1)
        model_payload = _model_call_payload(
            method="generate_text_to_image",
            model=getattr(client, "_model", job.model_name),
            image_size=image_size,
            quality=quality,
            result_count=result_count,
            provider="primary_openai_compatible",
        )
        _log_event(session, job_id, "model_call_started", "Calling image model", model_payload)
        try:
            result: ImageResult = client.generate_text_to_image(
                prompt=kwargs.get("prompt", job.prompt),
                negative_prompt=kwargs.get("negative_prompt", job.negative_prompt),
                image_size=image_size,
                quality=quality,
                output_format=kwargs.get("output_format", job.output_format or "png"),
                result_count=result_count,
                style_preset=kwargs.get("style_preset"),
            )
        except Exception as exc:
            _record_model_call_failed(session, job_id, exc, model_payload)
            backup_result = _try_backup_generation(
                session=session,
                job_id=job_id,
                log=log,
                primary_error=exc,
                backup_method="generate_text_to_image",
                prompt=kwargs.get("prompt", job.prompt),
                negative_prompt=kwargs.get("negative_prompt", job.negative_prompt),
                image_paths=None,
                image_size=image_size,
                aspect_ratio=kwargs.get("aspect_ratio", job.aspect_ratio),
                quality=quality,
                result_count=result_count,
            )
            if backup_result is None:
                raise
            result = backup_result
            model_payload = _model_call_payload(
                method="generate_text_to_image",
                model=BACKUP_PROVIDER,
                image_size=image_size,
                quality=quality,
                result_count=result_count,
                provider=BACKUP_PROVIDER,
            )
        log.info(
            "image_generation_completed",
            provider=result.provider,
            images_count=len(result.images),
            elapsed_ms=round(result.elapsed_ms, 1),
            openai_request_id=result.request_id,
        )
        _log_event(
            session,
            job_id,
            "model_call_succeeded",
            f"Received {len(result.images)} images",
            _model_call_payload(
                method="generate_text_to_image",
                model=(getattr(client, "_model", job.model_name) if result.provider != BACKUP_PROVIDER else BACKUP_PROVIDER),
                image_size=image_size,
                quality=quality,
                result_count=result_count,
                provider=result.provider,
                elapsed_ms=result.elapsed_ms,
                images_count=len(result.images),
                request_id=result.request_id,
            ),
        )
        _log_event(session, job_id, "openai_called", f"Received {len(result.images)} images", {
            "request_id": result.request_id,
            "usage": result.usage,
            "provider": result.provider,
        })
        active_job = _reload_job_if_active(session, job_id, log)
        if active_job is None:
            _commit(session)
            return {"job_id": job_id, "status": "terminal_skip"}
        job = active_job

        # 3. Upload results
        assets = _upload_result_images(session, job, result, log)
        log.info("results_uploaded", asset_count=len(assets))
        _log_event(session, job_id, "results_uploaded", f"{len(assets)} assets created")

        # 4. Mark succeeded
        _set_status(
            session, job, "succeeded",
            openai_request_id=result.request_id,
            openai_usage=result.usage,
        )
        _log_event(session, job_id, "job_succeeded", f"Job completed with {len(assets)} images")
        log.info("task_succeeded", asset_ids=[str(a.id) for a in assets])

        _commit(session)
        return {
            "job_id": job_id,
            "status": "succeeded",
            "asset_ids": [str(a.id) for a in assets],
        }

    except Exception as exc:
        _commit(session, "rollback")
        log.error(
            "task_exception",
            error_type=type(exc).__name__,
            error_message=str(exc),
        )
        raise


@celery_app.task(
    bind=True,
    base=ImageTask,
    name="app.workers.image_tasks.image_to_image_task",
    queue="image_generation",
)
def image_to_image_task(self, job_id: str, reference_asset_ids: str | list[str], **kwargs: Any) -> dict:
    """
    Transform a reference image guided by a prompt.

    Expected kwargs: prompt, negative_prompt, aspect_ratio, image_size,
                     quality, output_format, result_count, reference_strength
    """
    log = _task_logger(job_id)
    log.info("task_started", task_type="image_to_image")

    session = _get_sync_session()
    try:
        job = _load_job(session, job_id)
        if job is None:
            _retry_job_not_ready(self, job_id, log)
        if _is_terminal(job):
            log.info("job_already_terminal", status=job.status)
            return {"job_id": job_id, "status": job.status}

        job = _mark_processing_and_commit(
            session,
            job,
            job_id,
            log,
            event_message="image_to_image task started",
        )
        if job is None:
            return {"job_id": job_id, "status": "terminal_skip"}

        reference_ids = (
            [reference_asset_ids]
            if isinstance(reference_asset_ids, str)
            else list(reference_asset_ids)
        )
        if not reference_ids:
            raise ValueError("At least one reference asset is required")
        if len(reference_ids) > 16:
            raise ValueError("At most 16 reference assets are supported by gpt-image-2")

        # Download reference assets
        stmt = (
            select(Asset)
            .where(Asset.id.in_(reference_ids), Asset.user_id == job.user_id)
        )
        result = session.execute(stmt)
        assets_by_id = {str(asset.id): asset for asset in result.scalars().all()}
        missing = [asset_id for asset_id in reference_ids if asset_id not in assets_by_id]
        if missing:
            raise ValueError(f"Reference assets not found or not accessible: {missing}")
        assets = [assets_by_id[asset_id] for asset_id in reference_ids]
        if any(not asset.public_url for asset in assets):
            raise ValueError("One or more reference assets are not uploaded")

        ref_paths: list[Path] = []
        for index, asset in enumerate(assets):
            log.info("asset_downloading", asset_id=str(asset.id), storage_key=asset.storage_key)
            ref_bytes = _download_asset_bytes(asset.storage_key, log)
            log.info("asset_downloaded", asset_id=str(asset.id), size_bytes=len(ref_bytes))
            suffix = Path(asset.storage_key).suffix or ".png"
            with tempfile.NamedTemporaryFile(
                delete=False,
                suffix=suffix,
                prefix=f"ref_{job_id}_{index}_",
            ) as ref_tmp:
                ref_tmp.write(ref_bytes)
                ref_path = Path(ref_tmp.name)
            ref_paths.append(ref_path)

        try:
            client = OpenAIImageClient()
            image_size = kwargs.get("image_size", job.image_size or "1024x1024")
            quality = kwargs.get("quality", job.quality or "high")
            result_count = kwargs.get("result_count", job.result_count or 1)
            model_payload = _model_call_payload(
                method="generate_image_to_image",
                model=getattr(client, "_model", job.model_name),
                image_size=image_size,
                quality=quality,
                result_count=result_count,
                provider="primary_openai_compatible",
            )
            _log_event(session, job_id, "model_call_started", "Calling image model", model_payload)
            try:
                result_img: ImageResult = client.generate_image_to_image(
                    prompt=kwargs.get("prompt", job.prompt),
                    input_image_paths=[str(path) for path in ref_paths],
                    image_size=image_size,
                    quality=quality,
                    output_format=kwargs.get("output_format", job.output_format or "png"),
                    result_count=result_count,
                    reference_strength=kwargs.get("reference_strength", 0.75),
                )
            except Exception as exc:
                _record_model_call_failed(session, job_id, exc, model_payload)
                backup_result = _try_backup_generation(
                    session=session,
                    job_id=job_id,
                    log=log,
                    primary_error=exc,
                    backup_method="generate_image_to_image",
                    prompt=kwargs.get("prompt", job.prompt),
                    negative_prompt=None,
                    image_paths=[str(path) for path in ref_paths],
                    image_size=image_size,
                    aspect_ratio=kwargs.get("aspect_ratio", job.aspect_ratio),
                    quality=quality,
                    result_count=result_count,
                )
                if backup_result is None:
                    raise
                result_img = backup_result
                model_payload = _model_call_payload(
                    method="generate_image_to_image",
                    model=BACKUP_PROVIDER,
                    image_size=image_size,
                    quality=quality,
                    result_count=result_count,
                    provider=BACKUP_PROVIDER,
                )
        finally:
            for ref_path in ref_paths:
                if ref_path.exists():
                    ref_path.unlink()

        log.info(
            "image_generation_completed",
            provider=result_img.provider,
            images_count=len(result_img.images),
            elapsed_ms=round(result_img.elapsed_ms, 1),
            openai_request_id=result_img.request_id,
        )
        _log_event(
            session,
            job_id,
            "model_call_succeeded",
            f"Received {len(result_img.images)} images",
            _model_call_payload(
                method="generate_image_to_image",
                model=(getattr(client, "_model", job.model_name) if result_img.provider != BACKUP_PROVIDER else BACKUP_PROVIDER),
                image_size=image_size,
                quality=quality,
                result_count=result_count,
                provider=result_img.provider,
                elapsed_ms=result_img.elapsed_ms,
                images_count=len(result_img.images),
                request_id=result_img.request_id,
            ),
        )
        _log_event(
            session,
            job_id,
            "openai_called",
            f"Received {len(result_img.images)} images",
            {"provider": result_img.provider, "request_id": result_img.request_id, "usage": result_img.usage},
        )
        active_job = _reload_job_if_active(session, job_id, log)
        if active_job is None:
            _commit(session)
            return {"job_id": job_id, "status": "terminal_skip"}
        job = active_job

        assets = _upload_result_images(session, job, result_img, log)
        log.info("results_uploaded", asset_count=len(assets))
        _log_event(session, job_id, "results_uploaded", f"{len(assets)} assets created")

        _set_status(
            session, job, "succeeded",
            openai_request_id=result_img.request_id,
            openai_usage=result_img.usage,
        )
        _log_event(session, job_id, "job_succeeded", f"Job completed with {len(assets)} images")
        log.info("task_succeeded", asset_ids=[str(a.id) for a in assets])

        _commit(session)
        return {
            "job_id": job_id,
            "status": "succeeded",
            "asset_ids": [str(a.id) for a in assets],
        }

    except Exception as exc:
        _commit(session, "rollback")
        log.error(
            "task_exception",
            error_type=type(exc).__name__,
            error_message=str(exc),
        )
        raise


@celery_app.task(
    bind=True,
    base=ImageTask,
    name="app.workers.image_tasks.edit_image_task",
    queue="image_generation",
)
def edit_image_task(
    self,
    job_id: str,
    original_asset_id: str,
    mask_asset_id: str,
    **kwargs: Any,
) -> dict:
    """
    Inpaint / edit a region of an image defined by a mask.

    Expected kwargs: prompt, negative_prompt, image_size, quality,
                     output_format, result_count

    Mask dimensions, PNG format, and alpha channel are re-validated here.
    """
    log = _task_logger(job_id)
    log.info("task_started", task_type="edit_image")

    session = _get_sync_session()
    try:
        job = _load_job(session, job_id)
        if job is None:
            _retry_job_not_ready(self, job_id, log)
        if _is_terminal(job):
            log.info("job_already_terminal", status=job.status)
            return {"job_id": job_id, "status": job.status}

        job = _mark_processing_and_commit(
            session,
            job,
            job_id,
            log,
            event_message="edit_image task started",
        )
        if job is None:
            return {"job_id": job_id, "status": "terminal_skip"}

        # Download and validate original + mask
        stmt_orig = select(Asset).where(Asset.id == original_asset_id, Asset.user_id == job.user_id)
        result_orig = session.execute(stmt_orig)
        orig_asset = result_orig.scalar_one_or_none()
        if orig_asset is None or not orig_asset.public_url:
            raise ValueError(f"Original asset {original_asset_id} not found or not accessible")

        stmt_mask = select(Asset).where(Asset.id == mask_asset_id, Asset.user_id == job.user_id)
        result_mask = session.execute(stmt_mask)
        mask_asset = result_mask.scalar_one_or_none()
        if mask_asset is None or not mask_asset.public_url:
            raise ValueError(f"Mask asset {mask_asset_id} not found or not accessible")

        log.info("assets_downloading")

        orig_bytes = _download_asset_bytes(orig_asset.storage_key, log)
        mask_bytes = _download_asset_bytes(mask_asset.storage_key, log)

        validation = validate_brush_mask_pair(orig_bytes, mask_bytes)
        log.info(
            "assets_downloaded",
            original_size=(validation.original_width, validation.original_height),
            mask_size=(validation.mask_width, validation.mask_height),
            mask_mode=validation.mask_mode,
            mask_alpha_min=validation.mask_alpha_min,
            mask_alpha_max=validation.mask_alpha_max,
        )

        # Save temp files
        with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as orig_tmp:
            orig_tmp.write(orig_bytes)
            orig_path = Path(orig_tmp.name)
        with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as mask_tmp:
            mask_tmp.write(mask_bytes)
            mask_path = Path(mask_tmp.name)

        user_prompt = kwargs.get("prompt", job.prompt)
        enhanced_prompt = EDIT_IMAGE_BRUSH_PROMPT_TEMPLATE.format(user_prompt=user_prompt)

        try:
            client = OpenAIImageClient()
            image_size = kwargs.get("image_size", job.image_size or "auto")
            quality = kwargs.get("quality", job.quality or "high")
            result_count = kwargs.get("result_count", job.result_count or 1)
            model_payload = _model_call_payload(
                method="edit_image_with_mask",
                model=getattr(client, "_model", job.model_name),
                image_size=image_size,
                quality=quality,
                result_count=result_count,
            )
            _log_event(session, job_id, "model_call_started", "Calling image model", model_payload)
            try:
                result_img: ImageResult = client.edit_image_with_mask(
                    prompt=enhanced_prompt,
                    input_image_path=str(orig_path),
                    mask_image_path=str(mask_path),
                    image_size=image_size,
                    quality=quality,
                    output_format=kwargs.get("output_format", job.output_format or "png"),
                    result_count=result_count,
                )
            except Exception as exc:
                _record_model_call_failed(session, job_id, exc, model_payload)
                raise
        finally:
            for p in (orig_path, mask_path):
                if p.exists():
                    p.unlink()

        log.info(
            "openai_completed",
            images_count=len(result_img.images),
            elapsed_ms=round(result_img.elapsed_ms, 1),
            openai_request_id=result_img.request_id,
        )
        _log_event(
            session,
            job_id,
            "model_call_succeeded",
            f"Received {len(result_img.images)} images",
            _model_call_payload(
                method="edit_image_with_mask",
                model=getattr(client, "_model", job.model_name),
                image_size=image_size,
                quality=quality,
                result_count=result_count,
                elapsed_ms=result_img.elapsed_ms,
                images_count=len(result_img.images),
                request_id=result_img.request_id,
            ),
        )
        _log_event(session, job_id, "openai_called", f"Received {len(result_img.images)} images")
        active_job = _reload_job_if_active(session, job_id, log)
        if active_job is None:
            _commit(session)
            return {"job_id": job_id, "status": "terminal_skip"}
        job = active_job

        assets = _upload_result_images(session, job, result_img, log, role="output_image")
        log.info("results_uploaded", asset_count=len(assets))
        _log_event(session, job_id, "results_uploaded", f"{len(assets)} assets created")

        _set_status(
            session, job, "succeeded",
            openai_request_id=result_img.request_id,
            openai_usage=result_img.usage,
        )
        _log_event(session, job_id, "job_succeeded", f"Job completed with {len(assets)} images")
        log.info("task_succeeded", asset_ids=[str(a.id) for a in assets])

        _commit(session)
        return {
            "job_id": job_id,
            "status": "succeeded",
            "asset_ids": [str(a.id) for a in assets],
        }

    except Exception as exc:
        _commit(session, "rollback")
        log.error(
            "task_exception",
            error_type=type(exc).__name__,
            error_message=str(exc),
        )
        raise
