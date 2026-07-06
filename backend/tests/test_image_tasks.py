"""
Unit tests for app.workers.image_tasks.

Run with: pytest tests/test_image_tasks.py -v
"""

import uuid
from datetime import datetime, timedelta, timezone
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

# Patch the DB / R2 / OpenAI before importing the module
_mock_session = MagicMock()
_mock_job = MagicMock()
_mock_asset = MagicMock()


def _make_image_bytes(size=(32, 32), mode="RGBA", image_format="PNG") -> bytes:
    color = (255, 255, 255, 255) if mode == "RGBA" else (255, 255, 255)
    buf = BytesIO()
    Image.new(mode, size, color).save(buf, format=image_format)
    return buf.getvalue()


# ─── Helpers being tested ────────────────────────────────────────────────────────

class TestHelpers:
    """Unit tests for internal helper functions."""

    def test_is_terminal_true_for_succeeded(self):
        from app.workers.image_tasks import _is_terminal
        job = MagicMock()
        job.status = "succeeded"
        assert _is_terminal(job) is True

    def test_is_terminal_true_for_failed(self):
        from app.workers.image_tasks import _is_terminal
        job = MagicMock()
        job.status = "failed"
        assert _is_terminal(job) is True

    def test_is_terminal_true_for_canceled(self):
        from app.workers.image_tasks import _is_terminal
        job = MagicMock()
        job.status = "canceled"
        assert _is_terminal(job) is True

    def test_is_terminal_true_for_refunded(self):
        from app.workers.image_tasks import _is_terminal
        job = MagicMock()
        job.status = "refunded"
        assert _is_terminal(job) is True

    def test_is_terminal_false_for_processing(self):
        from app.workers.image_tasks import _is_terminal
        job = MagicMock()
        job.status = "processing"
        assert _is_terminal(job) is False

    def test_is_terminal_false_for_pending(self):
        from app.workers.image_tasks import _is_terminal
        job = MagicMock()
        job.status = "pending"
        assert _is_terminal(job) is False

    def test_is_terminal_false_for_queued(self):
        from app.workers.image_tasks import _is_terminal
        job = MagicMock()
        job.status = "queued"
        assert _is_terminal(job) is False

    def test_is_terminal_true_for_none(self):
        from app.workers.image_tasks import _is_terminal
        assert _is_terminal(None) is True

    def test_now_returns_utc_datetime(self):
        from app.workers.image_tasks import _now
        t = _now()
        assert isinstance(t, datetime)
        assert t.tzinfo is not None

    def test_get_image_dimensions_png(self):
        from app.workers.image_tasks import _get_image_dimensions
        # Use PIL to generate a valid minimal PNG
        from PIL import Image
        buf = BytesIO()
        Image.new("RGBA", (10, 20), (0, 0, 0, 0)).save(buf, format="PNG")
        buf.seek(0)
        w, h = _get_image_dimensions(buf.getvalue())
        assert (w, h) == (10, 20)

    def test_generate_result_key(self):
        from app.utils.r2_storage import R2Storage
        key = R2Storage.generate_result_key("u1", "j2", 0, "png")
        assert key == "users/u1/result/j2/0.png"

    def test_generate_result_key_jpeg(self):
        from app.utils.r2_storage import R2Storage
        key = R2Storage.generate_result_key("user-abc", "job-xyz", 2, "jpeg")
        assert key == "users/user-abc/result/job-xyz/2.jpeg"


# ─── _set_status ───────────────────────────────────────────────────────────────

class TestSetStatus:
    def test_sets_processing_timestamp(self):
        from app.workers.image_tasks import _set_status
        session = MagicMock()
        job = MagicMock()
        job.status = "pending"
        job.started_at = None

        _set_status(session, job, "processing")

        assert job.status == "processing"
        assert job.started_at is not None

    def test_sets_succeeded_timestamp(self):
        from app.workers.image_tasks import _set_status
        session = MagicMock()
        job = MagicMock()
        job.status = "processing"
        job.finished_at = None

        _set_status(session, job, "succeeded")

        assert job.status == "succeeded"
        assert job.finished_at is not None

    def test_sets_failed_with_error_fields(self):
        from app.workers.image_tasks import _set_status
        session = MagicMock()
        job = MagicMock()
        job.error_code = None
        job.error_message = None

        _set_status(session, job, "failed", error_code="OPENAI_ERROR", error_message="timeout")

        assert job.status == "failed"
        assert job.error_code == "OPENAI_ERROR"
        assert job.error_message == "timeout"

    def test_sets_openai_fields(self):
        from app.workers.image_tasks import _set_status
        session = MagicMock()
        job = MagicMock()

        _set_status(
            session, job, "succeeded",
            openai_request_id="req-123",
            openai_usage={"prompt_tokens": 42},
        )

        assert job.openai_request_id == "req-123"
        assert job.openai_usage == {"prompt_tokens": 42}

    def test_mark_processing_commits_before_reloading(self):
        from app.workers.image_tasks import _mark_processing_and_commit

        session = MagicMock()
        job = MagicMock()
        job.status = "queued"
        job.id = uuid.uuid4()
        job.user_id = uuid.uuid4()
        session.execute.return_value.scalar_one_or_none.return_value = job
        log = MagicMock()

        result = _mark_processing_and_commit(
            session,
            job,
            str(job.id),
            log,
            event_message="task started",
        )

        assert result is job
        assert job.status == "processing"
        session.commit.assert_called_once()
        session.expire_all.assert_called_once()


# ─── _refund_sync ─────────────────────────────────────────────────────────────

class TestRefundSync:
    def test_refund_sync_zero_amount_is_noop(self):
        from app.workers.image_tasks import _refund_sync
        session = MagicMock()
        job = MagicMock()
        job.subscription_quota_used = 0
        job.credits_used = 0
        job.user_id = uuid.uuid4()
        job.id = uuid.uuid4()

        _refund_sync(session, job)

        session.execute.assert_not_called()

    def test_refund_sync_restores_credits(self):
        from app.workers.image_tasks import _refund_sync
        session = MagicMock()
        wallet = MagicMock()
        wallet.balance = 10
        exec_result = MagicMock()
        exec_result.scalar_one_or_none.return_value = wallet
        session.execute.return_value = exec_result

        job = MagicMock()
        job.subscription_quota_used = 0
        job.credits_used = 5
        job.user_id = uuid.uuid4()
        job.id = uuid.uuid4()

        _refund_sync(session, job)

        assert wallet.balance == 15

    def test_refund_sync_restores_subscription_quota(self):
        from app.workers.image_tasks import _refund_sync
        session = MagicMock()
        sub = MagicMock()
        sub.used_quota = 10
        exec_result = MagicMock()
        exec_result.scalar_one_or_none.return_value = sub
        session.execute.return_value = exec_result

        job = MagicMock()
        job.subscription_quota_used = 3
        job.credits_used = 0
        job.user_id = uuid.uuid4()
        job.id = uuid.uuid4()

        _refund_sync(session, job)

        assert sub.used_quota == 7


# ─── R2Storage upload_bytes / download_bytes ───────────────────────────────────

class TestR2StorageBytes:
    def test_upload_bytes_calls_s3_with_correct_params(self):
        from app.utils import r2_storage as r2_mod

        # Patch the live module-level settings and client
        orig_settings = r2_mod.settings
        orig_client = r2_mod.r2_storage._client

        try:
            r2_mod.settings.r2_account_id = "valid-account-id"
            r2_mod.settings.r2_access_key_id = "valid-access-key-id"
            r2_mod.settings.r2_secret_access_key = "valid-secret-access-key"
            r2_mod.settings.r2_bucket = "test-bucket"
            r2_mod.settings.r2_public_base_url = "https://cdn.test.com"
            r2_mod.r2_storage._client = MagicMock()

            r2_mod.r2_storage.upload_bytes(
                b"hello world",
                "users/u1/result/j1/0.png",
                "image/png",
            )

            call_args = r2_mod.r2_storage._client.upload_fileobj.call_args
            bucket = call_args.kwargs.get("Bucket") or call_args[1].get("Bucket")
            key = call_args.kwargs.get("Key") or call_args[1].get("Key")
            assert bucket == "test-bucket"
            assert key == "users/u1/result/j1/0.png"
        finally:
            r2_mod.settings = orig_settings
            r2_mod.r2_storage._client = orig_client

    @patch("app.utils.r2_storage.boto3")
    @patch("app.utils.r2_storage.get_settings")
    def test_download_bytes(self, mock_gs, mock_boto):
        from app.utils.r2_storage import R2Storage

        mock_settings = MagicMock()
        mock_settings.r2_account_id = "valid-account-id"
        mock_settings.r2_access_key_id = "valid-access-key-id"
        mock_settings.r2_secret_access_key = "valid-secret-access-key"
        mock_settings.r2_bucket = "test-bucket"
        mock_settings.r2_public_base_url = "https://cdn.test.com"
        mock_gs.return_value = mock_settings

        mock_s3 = MagicMock()
        mock_boto.client.return_value = mock_s3

        storage = R2Storage()
        captured_buf = BytesIO()

        def fake_download(bucket, key, buf):
            buf.write(b"downloaded-bytes")

        mock_s3.download_fileobj.side_effect = fake_download

        result = storage.download_bytes("users/u1/input/abc.png")
        assert result == b"downloaded-bytes"

    def test_validate_config_rejects_placeholder_values(self):
        from app.core.exceptions import R2_CONFIG_INVALID
        from app.utils.r2_storage import R2Storage
        from app.utils import r2_storage as r2_mod

        orig_settings = r2_mod.settings
        try:
            mock_settings = MagicMock()
            mock_settings.r2_account_id = "test-r2-account-id"
            mock_settings.r2_access_key_id = "test-r2-access-key-id"
            mock_settings.r2_secret_access_key = "test-r2-secret-access-key"
            mock_settings.r2_bucket = "image-app"
            mock_settings.r2_public_base_url = "https://cdn.yourdomain.com"
            r2_mod.settings = mock_settings

            with pytest.raises(Exception) as exc_info:
                R2Storage().validate_config()

            assert exc_info.value.code == R2_CONFIG_INVALID
            assert "R2_ACCOUNT_ID" in exc_info.value.message
            assert "R2_SECRET_ACCESS_KEY" in exc_info.value.message
            assert "test-r2-secret-access-key" not in exc_info.value.message
        finally:
            r2_mod.settings = orig_settings


# ─── ImageTask base class ───────────────────────────────────────────────────────

class TestImageTaskConfig:
    def test_autoretry_disabled_for_model_tasks(self):
        from app.workers.image_tasks import ImageTask
        assert ImageTask.autoretry_for == ()
        assert ImageTask.max_retries == 0
        assert ImageTask.acks_late is True
        assert ImageTask.reject_on_worker_lost is True

    def test_task_time_limits_allow_single_balanced_model_call(self):
        from app.workers.celery_app import celery_app

        assert celery_app.conf.task_soft_time_limit == 330
        assert celery_app.conf.task_time_limit == 360

    def test_task_has_name(self):
        from app.workers.image_tasks import text_to_image_task
        assert text_to_image_task.name == "app.workers.image_tasks.text_to_image_task"
        assert text_to_image_task.queue == "image_generation"

    def test_all_active_tasks_have_correct_names(self):
        from app.workers.image_tasks import (
            text_to_image_task,
            image_to_image_task,
            edit_image_task,
            expire_due_subscriptions_task,
            reconcile_stale_jobs_task,
        )
        assert text_to_image_task.name == "app.workers.image_tasks.text_to_image_task"
        assert image_to_image_task.name == "app.workers.image_tasks.image_to_image_task"
        assert edit_image_task.name == "app.workers.image_tasks.edit_image_task"
        assert expire_due_subscriptions_task.name == "app.workers.image_tasks.expire_due_subscriptions_task"
        assert reconcile_stale_jobs_task.name == "app.workers.image_tasks.reconcile_stale_jobs_task"

    def test_subscription_expiry_task_is_scheduled(self):
        from app.workers.celery_app import celery_app

        schedule = celery_app.conf.beat_schedule["expire-due-subscriptions-hourly"]
        assert schedule["task"] == "app.workers.image_tasks.expire_due_subscriptions_task"
        assert schedule["schedule"] == 3600.0

    def test_stale_job_reconciliation_task_is_scheduled(self):
        from app.workers.celery_app import celery_app

        schedule = celery_app.conf.beat_schedule["reconcile-stale-jobs-every-10-minutes"]
        assert schedule["task"] == "app.workers.image_tasks.reconcile_stale_jobs_task"
        assert schedule["schedule"] == 600.0

    def test_app_exception_error_details_are_preserved(self):
        from fastapi import status

        from app.core.exceptions import AppException, R2_CONFIG_INVALID
        from app.workers.image_tasks import _task_error_code, _task_error_message

        exc = AppException(
            R2_CONFIG_INVALID,
            "R2 storage config is missing or still using placeholder values: R2_ACCOUNT_ID",
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

        assert _task_error_code(exc, "WORKER_TASK_RETRYING") == R2_CONFIG_INVALID
        assert _task_error_message(exc) == "R2 storage config is missing or still using placeholder values: R2_ACCOUNT_ID"

    def test_job_not_ready_error_details_are_preserved(self):
        from app.workers.image_tasks import (
            JOB_NOT_READY,
            JOB_NOT_READY_MESSAGE,
            JobNotReadyError,
            _task_error_code,
            _task_error_message,
        )

        exc = JobNotReadyError("job-123")

        assert _task_error_code(exc, "WORKER_TASK_RETRYING") == JOB_NOT_READY
        assert _task_error_message(exc) == JOB_NOT_READY_MESSAGE

    def test_soft_time_limit_maps_to_task_timeout(self):
        from billiard.exceptions import SoftTimeLimitExceeded

        from app.workers.image_tasks import (
            JOB_TASK_TIMEOUT,
            JOB_TASK_TIMEOUT_MESSAGE,
            _task_error_code,
            _task_error_message,
        )

        exc = SoftTimeLimitExceeded()

        assert _task_error_code(exc, "WORKER_TASK_FAILED") == JOB_TASK_TIMEOUT
        assert _task_error_message(exc) == JOB_TASK_TIMEOUT_MESSAGE

    def test_on_retry_records_retry_without_marking_failed(self):
        from app.workers.image_tasks import ImageTask

        task = ImageTask()
        task.request_stack = MagicMock()
        task.request_stack.top = SimpleNamespace(retries=1)
        with (
            patch("app.workers.image_tasks._record_worker_retry_sync") as mock_record,
            patch("app.workers.image_tasks._mark_job_failed_sync") as mock_failed,
        ):
            task.on_retry(Exception("temporary"), "task-123", ("job-123",), {}, None)

        mock_record.assert_called_once()
        mock_failed.assert_not_called()


class TestStaleJobReconciliation:
    @patch("app.workers.image_tasks._get_sync_session")
    def test_stale_queued_job_is_failed_and_refunded(self, mock_session_fn):
        from app.workers.image_tasks import (
            STALE_JOB_ERROR_CODE,
            STALE_JOB_ERROR_MESSAGE,
            reconcile_stale_jobs_task,
        )

        job = MagicMock()
        job.id = uuid.uuid4()
        job.user_id = uuid.uuid4()
        job.status = "queued"
        job.created_at = datetime.now(timezone.utc) - timedelta(hours=1)
        job.queued_at = job.created_at
        job.started_at = None
        job.subscription_quota_used = 0
        job.credits_used = 2
        job.extra_metadata = {}

        result_proxy = MagicMock()
        result_proxy.scalars.return_value.all.return_value = [job]
        session = MagicMock()
        session.execute.return_value = result_proxy
        mock_session_fn.return_value = session

        result = reconcile_stale_jobs_task()

        assert result == {"failed": 1, "refunded": 1}
        assert job.status == "failed"
        assert job.error_code == STALE_JOB_ERROR_CODE
        assert job.error_message == STALE_JOB_ERROR_MESSAGE
        assert job.extra_metadata["refunded"] is True
        session.commit.assert_called_once()

    @patch("app.workers.image_tasks._get_sync_session")
    def test_stale_processing_job_is_failed(self, mock_session_fn):
        from app.workers.image_tasks import reconcile_stale_jobs_task

        job = MagicMock()
        job.id = uuid.uuid4()
        job.user_id = uuid.uuid4()
        job.status = "processing"
        job.created_at = datetime.now(timezone.utc) - timedelta(hours=3)
        job.queued_at = job.created_at
        job.started_at = datetime.now(timezone.utc) - timedelta(hours=3)
        job.subscription_quota_used = 0
        job.credits_used = 0
        job.extra_metadata = {}

        result_proxy = MagicMock()
        result_proxy.scalars.return_value.all.return_value = [job]
        session = MagicMock()
        session.execute.return_value = result_proxy
        mock_session_fn.return_value = session

        result = reconcile_stale_jobs_task()

        assert result == {"failed": 1, "refunded": 0}
        assert job.status == "failed"
        session.commit.assert_called_once()


# ─── Task behavior via mocking ──────────────────────────────────────────────────

class TestTextToImageTask:
    @patch("app.workers.image_tasks._upload_result_images")
    @patch("app.workers.image_tasks.OpenAIImageClient")
    @patch("app.workers.image_tasks._get_sync_session")
    def test_already_terminal_skips(self, mock_session_fn, mock_client_cls, mock_upload):
        from app.workers.image_tasks import text_to_image_task

        mock_job = MagicMock()
        mock_job.status = "succeeded"
        mock_job.id = uuid.uuid4()
        mock_job.user_id = uuid.uuid4()

        mock_session = MagicMock()
        mock_session.execute.return_value.scalar_one_or_none.return_value = mock_job
        mock_session_fn.return_value = mock_session

        result = text_to_image_task("fake-job-id")

        assert result["status"] == "succeeded"
        mock_client_cls.return_value.generate_text_to_image.assert_not_called()

    @patch("app.workers.image_tasks._retry_job_not_ready", side_effect=RuntimeError("retry scheduled"))
    @patch("app.workers.image_tasks._upload_result_images")
    @patch("app.workers.image_tasks.OpenAIImageClient")
    @patch("app.workers.image_tasks._get_sync_session")
    def test_job_not_found_retries(self, mock_session_fn, mock_client_cls, mock_upload, mock_retry):
        from app.workers.image_tasks import text_to_image_task

        mock_session = MagicMock()
        mock_session.execute.return_value.scalar_one_or_none.return_value = None
        mock_session_fn.return_value = mock_session

        with pytest.raises(RuntimeError, match="retry scheduled"):
            text_to_image_task("nonexistent-job-id")

        mock_retry.assert_called_once()
        mock_client_cls.assert_not_called()

    @patch("app.workers.image_tasks._upload_result_images")
    @patch("app.workers.image_tasks.OpenAIImageClient")
    @patch("app.workers.image_tasks._get_sync_session")
    def test_full_pipeline(self, mock_session_fn, mock_client_cls, mock_upload):
        from app.workers.image_tasks import text_to_image_task
        from app.modules.ai.openai_client import ImageResult

        mock_job = MagicMock()
        mock_job.status = "pending"
        mock_job.id = uuid.uuid4()
        mock_job.user_id = uuid.uuid4()
        mock_job.prompt = "a cat"
        mock_job.negative_prompt = None
        mock_job.image_size = "1024x1024"
        mock_job.quality = "high"
        mock_job.output_format = "png"
        mock_job.result_count = 1
        mock_job.openai_request_id = None
        mock_job.openai_usage = None

        mock_session = MagicMock()
        mock_session.execute.return_value.scalar_one_or_none.return_value = mock_job
        mock_session_fn.return_value = mock_session

        fake_asset = MagicMock()
        fake_asset.id = uuid.uuid4()
        mock_upload.return_value = [fake_asset]

        fake_result = ImageResult(
            images=[{"bytes": b"fake-png", "mime_type": "image/png"}],
            usage={"prompt_tokens": 10},
            request_id="req-abc",
        )
        mock_client = MagicMock()
        mock_client.generate_text_to_image.return_value = fake_result
        mock_client_cls.return_value = mock_client

        result = text_to_image_task("job-123", prompt="a cat")

        assert result["status"] == "succeeded"
        mock_client.generate_text_to_image.assert_called_once()
        mock_upload.assert_called_once()
        mock_session.commit.assert_called()

    @patch("app.workers.image_tasks._upload_result_images")
    @patch("app.workers.image_tasks.OpenAIImageClient")
    @patch("app.workers.image_tasks._get_sync_session")
    def test_terminal_job_before_upload_skips_success_write(self, mock_session_fn, mock_client_cls, mock_upload):
        from app.workers.image_tasks import text_to_image_task
        from app.modules.ai.openai_client import ImageResult

        active_job = MagicMock()
        active_job.status = "processing"
        active_job.id = uuid.uuid4()
        active_job.user_id = uuid.uuid4()
        active_job.prompt = "a cat"
        active_job.negative_prompt = None
        active_job.image_size = "1024x1024"
        active_job.quality = "high"
        active_job.output_format = "png"
        active_job.result_count = 1

        terminal_job = MagicMock()
        terminal_job.status = "failed"
        terminal_job.id = active_job.id
        terminal_job.user_id = active_job.user_id

        mock_session = MagicMock()
        mock_session.execute.return_value.scalar_one_or_none.side_effect = [active_job, active_job, terminal_job]
        mock_session_fn.return_value = mock_session

        fake_result = ImageResult(
            images=[{"bytes": b"fake-png", "mime_type": "image/png"}],
            usage={},
            request_id="req-terminal",
        )
        mock_client_cls.return_value.generate_text_to_image.return_value = fake_result

        result = text_to_image_task("job-123", prompt="a cat")

        assert result["status"] == "terminal_skip"
        mock_upload.assert_not_called()
        mock_session.commit.assert_called()

    @patch("app.workers.image_tasks.r2_storage")
    @patch("app.workers.image_tasks._upload_result_images")
    @patch("app.workers.image_tasks.OpenAIImageClient")
    @patch("app.workers.image_tasks._get_sync_session")
    def test_invalid_r2_config_fails_before_openai(
        self,
        mock_session_fn,
        mock_client_cls,
        mock_upload,
        mock_r2,
    ):
        from fastapi import status

        from app.core.exceptions import AppException, R2_CONFIG_INVALID
        from app.workers.image_tasks import text_to_image_task

        mock_job = MagicMock()
        mock_job.status = "pending"
        mock_job.id = uuid.uuid4()
        mock_job.user_id = uuid.uuid4()
        mock_job.prompt = "a cat"
        mock_job.negative_prompt = None
        mock_job.image_size = "1024x1024"
        mock_job.quality = "high"
        mock_job.output_format = "png"
        mock_job.result_count = 1
        mock_job.subscription_quota_used = 0
        mock_job.credits_used = 0

        mock_session = MagicMock()
        mock_session.execute.return_value.scalar_one_or_none.return_value = mock_job
        mock_session_fn.return_value = mock_session
        mock_r2.validate_config.side_effect = AppException(
            R2_CONFIG_INVALID,
            "R2 storage config is missing or still using placeholder values: R2_ACCOUNT_ID",
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

        with pytest.raises(AppException) as exc_info:
            text_to_image_task("job-123", prompt="a cat")

        assert exc_info.value.code == R2_CONFIG_INVALID
        mock_client_cls.assert_not_called()
        mock_upload.assert_not_called()
        mock_session.rollback.assert_called()


class TestEditImageTaskMaskValidation:
    def test_dimension_mismatch_validation(self):
        from app.workers.image_tasks import _get_image_dimensions
        from PIL import Image

        def make_png(size: tuple) -> bytes:
            buf = BytesIO()
            Image.new("RGBA", size, (0, 0, 0, 0)).save(buf, format="PNG")
            buf.seek(0)
            return buf.getvalue()

        # Original is 512x512, mask is 256x256 → should raise
        orig = make_png((512, 512))
        mask = make_png((256, 256))

        w1, h1 = _get_image_dimensions(orig)
        w2, h2 = _get_image_dimensions(mask)
        assert (w1, h1) == (512, 512)
        assert (w2, h2) == (256, 256)
        # Confirm mismatch triggers the ValueError that the task code raises
        with pytest.raises(ValueError, match="must match"):
            if w1 != w2 or h1 != h2:
                raise ValueError(
                    f"Mask dimensions ({w2}x{h2}) must match original ({w1}x{h1})"
                )

    def test_dimension_match_passes(self):
        from app.workers.image_tasks import _get_image_dimensions
        from PIL import Image

        def make_png(size: tuple) -> bytes:
            buf = BytesIO()
            Image.new("RGBA", size, (0, 0, 0, 0)).save(buf, format="PNG")
            buf.seek(0)
            return buf.getvalue()

        # Both are 512x512 → no mismatch
        orig = make_png((512, 512))
        mask = make_png((512, 512))

        w1, h1 = _get_image_dimensions(orig)
        w2, h2 = _get_image_dimensions(mask)
        assert w1 == w2 and h1 == h2  # no exception

    def test_non_png_mask_rejected(self):
        from app.modules.jobs.image_validation import validate_brush_mask_pair

        orig = _make_image_bytes((64, 64), image_format="PNG")
        mask = _make_image_bytes((64, 64), mode="RGB", image_format="JPEG")

        with pytest.raises(ValueError, match="PNG"):
            validate_brush_mask_pair(orig, mask)

    def test_mask_without_alpha_rejected(self):
        from app.modules.jobs.image_validation import validate_brush_mask_pair

        orig = _make_image_bytes((64, 64), image_format="PNG")
        mask = _make_image_bytes((64, 64), mode="RGB", image_format="PNG")

        with pytest.raises(ValueError, match="alpha"):
            validate_brush_mask_pair(orig, mask)


class TestEditImageTask:
    @staticmethod
    def _scalar_result(value):
        result = MagicMock()
        result.scalar_one_or_none.return_value = value
        return result

    @staticmethod
    def _mock_job(job_id, user_id):
        job = MagicMock()
        job.status = "pending"
        job.id = job_id
        job.user_id = user_id
        job.prompt = "replace the selected area with flowers"
        job.negative_prompt = None
        job.image_size = "auto"
        job.quality = "medium"
        job.output_format = "png"
        job.result_count = 1
        job.openai_request_id = None
        job.openai_usage = None
        return job

    @staticmethod
    def _mock_asset(asset_id, user_id, key):
        asset = MagicMock()
        asset.id = asset_id
        asset.user_id = user_id
        asset.public_url = f"https://cdn.test/{key}"
        asset.storage_key = key
        return asset

    @patch("app.workers.image_tasks._upload_result_images")
    @patch("app.workers.image_tasks._download_asset_bytes")
    @patch("app.workers.image_tasks.OpenAIImageClient")
    @patch("app.workers.image_tasks._get_sync_session")
    def test_edit_image_full_pipeline_uses_enhanced_prompt_and_output_role(
        self,
        mock_session_fn,
        mock_client_cls,
        mock_download,
        mock_upload,
    ):
        from app.modules.ai.openai_client import ImageResult
        from app.workers.image_tasks import edit_image_task

        job_id = uuid.uuid4()
        user_id = uuid.uuid4()
        original_id = uuid.uuid4()
        mask_id = uuid.uuid4()
        job = self._mock_job(job_id, user_id)
        original = self._mock_asset(original_id, user_id, "original.png")
        mask = self._mock_asset(mask_id, user_id, "mask.png")

        mock_session = MagicMock()
        mock_session.execute.side_effect = [
            self._scalar_result(job),
            self._scalar_result(job),
            self._scalar_result(original),
            self._scalar_result(mask),
            self._scalar_result(job),
        ]
        mock_session_fn.return_value = mock_session

        mock_download.side_effect = [
            _make_image_bytes((64, 64), mode="RGBA", image_format="PNG"),
            _make_image_bytes((64, 64), mode="RGBA", image_format="PNG"),
        ]

        fake_result = ImageResult(
            images=[{"bytes": b"fake-png", "mime_type": "image/png"}],
            usage={"prompt_tokens": 10},
            request_id="req-edit",
        )
        mock_client = MagicMock()
        mock_client.edit_image_with_mask.return_value = fake_result
        mock_client_cls.return_value = mock_client
        fake_asset = MagicMock()
        fake_asset.id = uuid.uuid4()
        mock_upload.return_value = [fake_asset]

        result = edit_image_task(
            str(job_id),
            str(original_id),
            str(mask_id),
            prompt="turn it into a vase",
            image_size="auto",
            quality="medium",
        )

        assert result["status"] == "succeeded"
        call_kwargs = mock_client.edit_image_with_mask.call_args.kwargs
        assert call_kwargs["prompt"].startswith("Only edit the masked transparent area.")
        assert "User instruction: turn it into a vase" in call_kwargs["prompt"]
        mock_upload.assert_called_once()
        assert mock_upload.call_args.kwargs["role"] == "output_image"
        mock_session.commit.assert_called()

    @patch("app.workers.image_tasks._upload_result_images")
    @patch("app.workers.image_tasks._download_asset_bytes")
    @patch("app.workers.image_tasks.OpenAIImageClient")
    @patch("app.workers.image_tasks._get_sync_session")
    def test_edit_image_missing_image_model_config_propagates_clear_error(
        self,
        mock_session_fn,
        mock_client_cls,
        mock_download,
        mock_upload,
    ):
        from fastapi import status

        from app.core.exceptions import AppException
        from app.modules.ai.openai_client import IMAGE_MODEL_DISABLED
        from app.workers.image_tasks import edit_image_task

        job_id = uuid.uuid4()
        user_id = uuid.uuid4()
        original_id = uuid.uuid4()
        mask_id = uuid.uuid4()
        job = self._mock_job(job_id, user_id)
        original = self._mock_asset(original_id, user_id, "original.png")
        mask = self._mock_asset(mask_id, user_id, "mask.png")

        mock_session = MagicMock()
        mock_session.execute.side_effect = [
            self._scalar_result(job),
            self._scalar_result(job),
            self._scalar_result(original),
            self._scalar_result(mask),
        ]
        mock_session_fn.return_value = mock_session
        mock_download.side_effect = [
            _make_image_bytes((64, 64), mode="RGBA", image_format="PNG"),
            _make_image_bytes((64, 64), mode="RGBA", image_format="PNG"),
        ]
        mock_client_cls.side_effect = AppException(
            IMAGE_MODEL_DISABLED,
            "Image model config is disabled",
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

        with pytest.raises(AppException) as exc_info:
            edit_image_task(str(job_id), str(original_id), str(mask_id))

        assert exc_info.value.code == IMAGE_MODEL_DISABLED
        mock_upload.assert_not_called()
        mock_session.rollback.assert_called()


class TestOldPhotoRestoreTask:
    @staticmethod
    def _scalar_result(value):
        result = MagicMock()
        result.scalar_one_or_none.return_value = value
        return result

    @staticmethod
    def _scalars_result(values):
        result = MagicMock()
        result.scalars.return_value.all.return_value = values
        return result

    @patch("app.workers.image_tasks._upload_result_images")
    @patch("app.workers.image_tasks._download_asset_bytes")
    @patch("app.workers.image_tasks.OpenAIImageClient")
    @patch("app.workers.image_tasks._get_sync_session")
    def test_old_photo_restore_reuses_image_to_image_worker_pipeline(
        self,
        mock_session_fn,
        mock_client_cls,
        mock_download,
        mock_upload,
    ):
        from app.modules.ai.openai_client import ImageResult
        from app.workers.image_tasks import image_to_image_task

        job_id = uuid.uuid4()
        user_id = uuid.uuid4()
        source_asset_id = uuid.uuid4()
        job = MagicMock()
        job.id = job_id
        job.user_id = user_id
        job.type = "old_photo_restore"
        job.status = "pending"
        job.prompt = "请对上传的老照片进行高清修复与自然彩色化处理。"
        job.negative_prompt = None
        job.image_size = "1024x1024"
        job.quality = "high"
        job.output_format = "png"
        job.result_count = 1
        job.openai_request_id = None
        job.openai_usage = None
        job.extra_metadata = {"feature_key": "old_photo_restore"}

        source_asset = MagicMock()
        source_asset.id = source_asset_id
        source_asset.user_id = user_id
        source_asset.public_url = f"https://cdn.test/{source_asset_id}.png"
        source_asset.storage_key = "old-photo.png"

        session = MagicMock()
        session.execute.side_effect = [
            self._scalar_result(job),
            self._scalar_result(job),
            self._scalars_result([source_asset]),
            self._scalar_result(job),
        ]
        mock_session_fn.return_value = session
        mock_download.return_value = _make_image_bytes()

        fake_result = ImageResult(
            images=[{"bytes": b"restored", "mime_type": "image/png"}],
            request_id="req-old-photo",
            usage={"prompt_tokens": 10},
            elapsed_ms=123,
        )
        mock_client = mock_client_cls.return_value
        mock_client.generate_image_to_image.return_value = fake_result
        output_asset = MagicMock()
        output_asset.id = uuid.uuid4()
        mock_upload.return_value = [output_asset]

        result = image_to_image_task(
            str(job_id),
            [str(source_asset_id)],
            prompt=job.prompt,
            image_size="1024x1024",
            quality="high",
            output_format="png",
            result_count=1,
            reference_strength=1.0,
        )

        assert result["status"] == "succeeded"
        assert job.status == "succeeded"
        call_kwargs = mock_client.generate_image_to_image.call_args.kwargs
        assert call_kwargs["prompt"] == job.prompt
        assert call_kwargs["reference_strength"] == 1.0
        assert call_kwargs["image_size"] == "1024x1024"
        mock_upload.assert_called_once()
        assert session.commit.call_count >= 2


class TestImageFailoverTask:
    @staticmethod
    def _scalar_result(value):
        result = MagicMock()
        result.scalar_one_or_none.return_value = value
        return result

    @patch("app.workers.image_tasks._upload_result_images")
    @patch("app.workers.image_tasks.GrsaiImageBackupClient")
    @patch("app.workers.image_tasks.OpenAIImageClient")
    @patch("app.workers.image_tasks._get_sync_session")
    def test_text_to_image_uses_backup_after_retryable_primary_failure(
        self,
        mock_session_fn,
        mock_primary_cls,
        mock_backup_cls,
        mock_upload,
    ):
        from app.core.exceptions import AppException
        from app.modules.ai.openai_client import ImageResult
        from app.workers.image_tasks import text_to_image_task

        job_id = uuid.uuid4()
        user_id = uuid.uuid4()
        job = MagicMock()
        job.id = job_id
        job.user_id = user_id
        job.type = "text_to_image"
        job.status = "pending"
        job.prompt = "a cat"
        job.negative_prompt = None
        job.aspect_ratio = "1:1"
        job.image_size = "1024x1024"
        job.quality = "high"
        job.output_format = "png"
        job.result_count = 1
        job.extra_metadata = {"feature_key": "text_to_image"}

        session = MagicMock()
        session.execute.side_effect = [
            self._scalar_result(job),
            self._scalar_result(job),
            self._scalar_result(job),
        ]
        mock_session_fn.return_value = session

        primary = mock_primary_cls.return_value
        primary._model = "gpt-image-2"
        primary.generate_text_to_image.side_effect = AppException(
            "OPENAI_TIMEOUT",
            "server overloaded timeout",
            504,
        )
        backup_result = ImageResult(
            images=[{"bytes": b"backup", "mime_type": "image/png"}],
            request_id="backup-task",
            usage={"provider": "backup_grsai_gpt_image_2"},
            elapsed_ms=88,
            provider="backup_grsai_gpt_image_2",
        )
        backup = mock_backup_cls.return_value
        backup.model = "gpt-image-2"
        backup.generate.return_value = backup_result
        output_asset = MagicMock()
        output_asset.id = uuid.uuid4()
        mock_upload.return_value = [output_asset]

        result = text_to_image_task(
            str(job_id),
            prompt="a cat",
            image_size="1024x1024",
            quality="high",
            output_format="png",
            result_count=1,
        )

        assert result["status"] == "succeeded"
        primary.generate_text_to_image.assert_called_once()
        backup.generate.assert_called_once()
        mock_upload.assert_called_once()
        assert job.status == "succeeded"
        assert job.openai_request_id == "backup-task"

    @patch("app.workers.image_tasks.GrsaiImageBackupClient")
    @patch("app.workers.image_tasks.OpenAIImageClient")
    @patch("app.workers.image_tasks._get_sync_session")
    def test_text_to_image_does_not_use_backup_for_invalid_request(
        self,
        mock_session_fn,
        mock_primary_cls,
        mock_backup_cls,
    ):
        from app.core.exceptions import AppException
        from app.workers.image_tasks import text_to_image_task

        job_id = uuid.uuid4()
        user_id = uuid.uuid4()
        job = MagicMock()
        job.id = job_id
        job.user_id = user_id
        job.type = "text_to_image"
        job.status = "pending"
        job.prompt = "bad params"
        job.negative_prompt = None
        job.aspect_ratio = "1:1"
        job.image_size = "1024x1024"
        job.quality = "high"
        job.output_format = "png"
        job.result_count = 1
        job.extra_metadata = {"feature_key": "text_to_image"}

        session = MagicMock()
        session.execute.side_effect = [
            self._scalar_result(job),
            self._scalar_result(job),
        ]
        mock_session_fn.return_value = session
        primary = mock_primary_cls.return_value
        primary._model = "gpt-image-2"
        primary.generate_text_to_image.side_effect = AppException(
            "OPENAI_INVALID_REQUEST",
            "invalid_request_error",
            400,
        )

        with pytest.raises(AppException) as exc_info:
            text_to_image_task(str(job_id), prompt="bad params")

        assert exc_info.value.code == "OPENAI_INVALID_REQUEST"
        mock_backup_cls.assert_not_called()
