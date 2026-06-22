import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import status

from app.core.exceptions import AppException
from app.modules.admin.jobs.service import AdminJobService
from app.modules.billing.service import EntitlementResult
from app.modules.jobs.models import Job
from app.modules.jobs.service import JOB_DISPATCH_FAILED, JobService


def _job(**overrides):
    now = datetime.now(timezone.utc)
    values = {
        "id": uuid.uuid4(),
        "user_id": uuid.uuid4(),
        "type": "text_to_image",
        "status": "queued",
        "prompt": "a cat",
        "negative_prompt": None,
        "model_name": "gpt-image-2",
        "aspect_ratio": "1:1",
        "image_size": "1024x1024",
        "quality": "high",
        "output_format": "png",
        "result_count": 1,
        "credits_cost": 2,
        "subscription_quota_used": 0,
        "credits_used": 2,
        "error_code": None,
        "error_message": None,
        "openai_request_id": None,
        "openai_usage": None,
        "extra_metadata": {"feature_key": "text_to_image"},
        "queued_at": None,
        "started_at": None,
        "finished_at": None,
        "created_at": now,
        "updated_at": now,
        "job_assets": [],
    }
    values.update(overrides)
    return SimpleNamespace(**values)


@pytest.mark.asyncio
async def test_user_job_dispatch_commits_before_celery_delay():
    session = AsyncMock()
    service = JobService(session)
    service._job_repo = MagicMock()
    service._job_repo.update_status = AsyncMock()
    service._job_repo.log_event = AsyncMock()

    events: list[str] = []

    async def commit():
        events.append("commit")

    def dispatch(*args, **kwargs):
        events.append("dispatch")
        return "celery-task-id"

    session.commit = AsyncMock(side_effect=commit)
    session.refresh = AsyncMock()
    service._dispatch_task = MagicMock(side_effect=dispatch)
    job = _job()

    task_id = await service._dispatch_and_mark_queued(
        job=job,
        user_id=job.user_id,
        task_name="text_to_image",
        payload={"job_id": str(job.id)},
    )

    assert task_id == "celery-task-id"
    assert events == ["commit", "dispatch", "commit"]
    service._job_repo.update_status.assert_awaited_once_with(
        job_id=job.id,
        user_id=job.user_id,
        status="queued",
    )
    assert service._job_repo.log_event.await_args_list[0].args[1] == "job_queued_for_dispatch"
    assert service._job_repo.log_event.await_args_list[1].args[1] == "job_dispatched"


@pytest.mark.asyncio
async def test_user_job_dispatch_failure_marks_failed_and_refunds_once():
    session = AsyncMock()
    service = JobService(session)
    service._job_repo = MagicMock()
    service._job_repo.get_user_job = AsyncMock()
    service._job_repo.update_status = AsyncMock()
    service._job_repo.log_event = AsyncMock()
    service._billing = MagicMock()
    service._billing.refund_for_failed_job = AsyncMock(
        return_value=EntitlementResult(
            total_cost=0,
            used_subscription=False,
            subscription_quota_used=0,
            credits_used=2,
        )
    )

    job = _job()
    service._job_repo.get_user_job.return_value = job

    await service._mark_dispatch_failed(job, job.user_id, RuntimeError("broker down"))

    service._billing.refund_for_failed_job.assert_awaited_once_with(
        user_id=job.user_id,
        job_id=job.id,
        job_subscription_quota_used=job.subscription_quota_used,
        job_credits_used=job.credits_used,
        job_type=job.type,
        feature_key="text_to_image",
    )
    service._job_repo.update_status.assert_awaited_once_with(
        job_id=job.id,
        user_id=job.user_id,
        status="failed",
        error_code=JOB_DISPATCH_FAILED,
        error_message="任务派发失败，已自动退回本次消耗，请稍后重试",
    )
    assert job.extra_metadata["refunded"] is True
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_user_job_dispatch_failure_raises_after_commit_and_refund():
    session = AsyncMock()
    service = JobService(session)
    service._job_repo = MagicMock()
    service._job_repo.update_status = AsyncMock()
    service._job_repo.log_event = AsyncMock()
    service._mark_dispatch_failed = AsyncMock()
    service._dispatch_task = MagicMock(side_effect=RuntimeError("broker down"))
    job = _job()

    with pytest.raises(AppException) as exc_info:
        await service._dispatch_and_mark_queued(
            job=job,
            user_id=job.user_id,
            task_name="text_to_image",
            payload={"job_id": str(job.id)},
        )

    assert exc_info.value.code == JOB_DISPATCH_FAILED
    assert exc_info.value.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    session.commit.assert_awaited_once()
    service._mark_dispatch_failed.assert_awaited_once()


@pytest.mark.asyncio
async def test_admin_retry_job_commits_before_celery_delay():
    session = AsyncMock()
    service = AdminJobService(session)
    admin = SimpleNamespace(id=uuid.uuid4())
    original = _job(status="failed")
    service._get_job_or_404 = AsyncMock(return_value=original)
    service._log_event = AsyncMock()

    events: list[str] = []

    async def commit():
        events.append("commit")

    async def refresh(obj):
        if isinstance(obj, Job):
            obj.id = obj.id or uuid.uuid4()
            obj.created_at = obj.created_at or datetime.now(timezone.utc)
            obj.updated_at = obj.updated_at or datetime.now(timezone.utc)

    def dispatch(*args, **kwargs):
        events.append("dispatch")
        return "celery-task-id"

    session.commit = AsyncMock(side_effect=commit)
    session.flush = AsyncMock()
    session.refresh = AsyncMock(side_effect=refresh)
    session.add = MagicMock()
    service._dispatch_retry_task = MagicMock(side_effect=dispatch)

    with patch("app.modules.admin.jobs.service.AdminAuditService.log_action", new_callable=AsyncMock):
        result = await service.retry_job(job_id=original.id, admin=admin)

    assert result.new_job is not None
    assert result.new_job.status == "queued"
    assert events == ["commit", "dispatch", "commit"]
    assert service._log_event.await_args_list[2].args[1] == "job_queued_for_dispatch"
    assert service._log_event.await_args_list[3].args[1] == "job_dispatched"
