"""
Comprehensive API tests for the FastAPI backend.

Run with: pytest tests/test_api.py -v

Covers:
  1. /health
  2. User auth (missing token, invalid token, valid token)
  3. POST /v1/assets/upload-url
  4. POST /v1/assets/confirm
  5. POST /v1/jobs/text-to-image
  6. POST /v1/jobs/edit-image
  7. Insufficient credits → 402
  8. Correct billing deduction on job creation
  9. Job failure → refund
 10. Cross-user isolation (assets, jobs)
"""

import hashlib
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from io import BytesIO
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from PIL import Image

from app.main import app
from app.modules.auth.dependencies import get_current_user_id
from tests.conftest import (
    client,
    auth_a,
    auth_b,
    token_a,
    token_b,
    user_a_id,
    user_b_id,
    mock_user,
    mock_wallet,
    mock_subscription,
    mock_asset,
    mock_job,
)
from app.modules.billing.service import EntitlementResult


@pytest.fixture(autouse=True)
def _skip_user_ban_lookup():
    with patch("app.modules.jobs.service.JobService._ensure_user_not_banned", new_callable=AsyncMock) as mock:
        mock.return_value = None
        yield


def _image_bytes(size=(64, 64), mode="RGBA", image_format="PNG") -> bytes:
    image = Image.new(mode, size, (255, 255, 255, 255) if mode == "RGBA" else (255, 255, 255))
    buffer = BytesIO()
    image.save(buffer, format=image_format)
    return buffer.getvalue()


@contextmanager
def _authenticated_as(user_id: uuid.UUID):
    previous = app.dependency_overrides.get(get_current_user_id)
    app.dependency_overrides[get_current_user_id] = lambda: user_id
    try:
        yield
    finally:
        if previous is None:
            app.dependency_overrides.pop(get_current_user_id, None)
        else:
            app.dependency_overrides[get_current_user_id] = previous


# ─── 1. Health ────────────────────────────────────────────────────────────────

class TestHealth:
    def test_health_returns_200(self, client):
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "timestamp" in data
        assert "environment" in data


# ─── 2. User Auth ─────────────────────────────────────────────────────────────

class TestAuth:
    def test_missing_auth_returns_401(self, client):
        response = client.get("/v1/me")
        assert response.status_code == 401
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == "USER_UNAUTHORIZED"

    def test_invalid_token_returns_401(self, client):
        response = client.get("/v1/me", headers={"Authorization": "Bearer invalid.token"})
        assert response.status_code == 401
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == "USER_UNAUTHORIZED"

    def test_valid_token_returns_user(self, client, auth_a, user_a_id):
        mock_billing_repo = AsyncMock()
        mock_billing_repo.create_wallet_if_not_exists = AsyncMock(return_value=mock_wallet(balance=0))
        mock_billing_repo.get_active_subscription = AsyncMock(return_value=None)

        with patch("app.modules.users.router.BillingRepository", return_value=mock_billing_repo):
            response = client.get("/v1/me", headers=auth_a)

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        # /v1/me wraps user data inside {"success": true, "data": {...}}
        assert data["data"]["id"] == str(user_a_id)


# ─── 3. Assets — upload-url ──────────────────────────────────────────────────

class TestAssetsUploadUrl:
    @patch("app.modules.assets.service.AssetRepository")
    @patch("app.modules.assets.service.r2_storage")
    def test_upload_url_returns_presigned_url(
        self, mock_r2, mock_asset_repo_cls, client, auth_a, user_a_id
    ):
        asset_id = uuid.uuid4()
        mock_repo = AsyncMock()
        mock_repo.create_asset = AsyncMock(
            return_value=MagicMock(id=asset_id)
        )
        mock_r2.generate_storage_key.return_value = f"users/{user_a_id}/{asset_id}/original/test.png"
        mock_r2.generate_upload_url.return_value = "https://r2.example.com/presigned-put"

        with patch("app.modules.assets.service.AssetRepository", return_value=mock_repo):
            response = client.post(
                "/v1/assets/upload-url",
                json={
                    "type": "original",
                    "mime_type": "image/png",
                    "file_size": 2048000,
                    "filename": "test.png",
                },
                headers=auth_a,
            )

        assert response.status_code == 200, response.json()
        data = response.json()["data"]
        assert "upload_url" in data
        assert "asset_id" in data
        assert "storage_key" in data
        assert data["asset_id"] == str(asset_id)

    def test_upload_url_rejects_unsupported_mime(self, client, auth_a):
        response = client.post(
            "/v1/assets/upload-url",
            json={
                "type": "original",
                "mime_type": "image/gif",
                "file_size": 1024,
                "filename": "x.gif",
            },
            headers=auth_a,
        )
        assert response.status_code == 422

    def test_upload_url_rejects_non_png_mask(self, client, auth_a):
        response = client.post(
            "/v1/assets/upload-url",
            json={
                "type": "mask",
                "mime_type": "image/jpeg",
                "file_size": 1024,
                "filename": "mask.jpg",
            },
            headers=auth_a,
        )
        assert response.status_code == 422


# ─── 4. Assets — confirm ───────────────────────────────────────────────────

class TestAssetsConfirm:
    @patch("app.modules.assets.service.AssetRepository")
    @patch("app.modules.assets.service.r2_storage")
    def test_confirm_returns_public_url(
        self, mock_r2, mock_asset_repo_cls, client, auth_a, user_a_id
    ):
        asset_id = uuid.uuid4()
        image_bytes = _image_bytes(size=(64, 64), mode="RGBA", image_format="PNG")
        checksum = hashlib.md5(image_bytes).hexdigest()
        public_url = f"https://cdn.example.com/users/{user_a_id}/{asset_id}/original/test.png"
        mock_asset = MagicMock()
        mock_asset.id = asset_id
        mock_asset.storage_key = f"users/{user_a_id}/original/{asset_id}.png"
        mock_asset.mime_type = "image/png"
        mock_asset.type = "original"
        mock_asset.file_size = len(image_bytes)

        mock_repo = AsyncMock()
        mock_repo.get_user_asset = AsyncMock(return_value=mock_asset)
        mock_repo.update = AsyncMock(return_value=MagicMock(id=asset_id))
        mock_r2.object_exists.return_value = True
        mock_r2.download_bytes.return_value = image_bytes
        mock_r2.get_public_url.return_value = public_url

        with patch("app.modules.assets.service.AssetRepository", return_value=mock_repo):
            response = client.post(
                "/v1/assets/confirm",
                json={
                    "asset_id": str(asset_id),
                    "width": 64,
                    "height": 64,
                    "checksum": checksum,
                },
                headers=auth_a,
            )

        assert response.status_code == 200, response.json()
        data = response.json()["data"]
        assert data["asset_id"] == str(asset_id)
        assert data["public_url"] == public_url
        assert data["width"] == 64
        assert data["height"] == 64

    @patch("app.modules.assets.service.AssetRepository")
    @patch("app.modules.assets.service.r2_storage")
    def test_confirm_rejects_fake_image_and_deletes_object(
        self, mock_r2, mock_asset_repo_cls, client, auth_a, user_a_id
    ):
        asset_id = uuid.uuid4()
        mock_asset = MagicMock()
        mock_asset.id = asset_id
        mock_asset.storage_key = f"users/{user_a_id}/original/{asset_id}.png"
        mock_asset.mime_type = "image/png"
        mock_asset.type = "original"
        mock_asset.file_size = len(b"not-an-image")

        mock_repo = AsyncMock()
        mock_repo.get_user_asset = AsyncMock(return_value=mock_asset)
        mock_r2.object_exists.return_value = True
        mock_r2.download_bytes.return_value = b"not-an-image"
        mock_r2.delete_object.return_value = True

        with patch("app.modules.assets.service.AssetRepository", return_value=mock_repo):
            response = client.post(
                "/v1/assets/confirm",
                json={
                    "asset_id": str(asset_id),
                    "width": 64,
                    "height": 64,
                },
                headers=auth_a,
            )

        assert response.status_code == 400
        assert response.json()["error"]["code"] == "INVALID_IMAGE_CONTENT"
        mock_r2.delete_object.assert_called_once_with(mock_asset.storage_key)

    @patch("app.modules.assets.service.AssetRepository")
    @patch("app.modules.assets.service.r2_storage")
    def test_confirm_rejects_checksum_mismatch(
        self, mock_r2, mock_asset_repo_cls, client, auth_a, user_a_id
    ):
        asset_id = uuid.uuid4()
        image_bytes = _image_bytes(size=(64, 64), mode="RGBA", image_format="PNG")
        mock_asset = MagicMock()
        mock_asset.id = asset_id
        mock_asset.storage_key = f"users/{user_a_id}/original/{asset_id}.png"
        mock_asset.mime_type = "image/png"
        mock_asset.type = "original"
        mock_asset.file_size = len(image_bytes)

        mock_repo = AsyncMock()
        mock_repo.get_user_asset = AsyncMock(return_value=mock_asset)
        mock_r2.object_exists.return_value = True
        mock_r2.download_bytes.return_value = image_bytes
        mock_r2.delete_object.return_value = True

        with patch("app.modules.assets.service.AssetRepository", return_value=mock_repo):
            response = client.post(
                "/v1/assets/confirm",
                json={
                    "asset_id": str(asset_id),
                    "width": 64,
                    "height": 64,
                    "checksum": "0" * 32,
                },
                headers=auth_a,
            )

        assert response.status_code == 400
        assert response.json()["error"]["code"] == "IMAGE_METADATA_MISMATCH"

    @patch("app.modules.assets.service.AssetRepository")
    def test_confirm_asset_not_found_returns_404(
        self, mock_asset_repo_cls, client, auth_a
    ):
        mock_repo = AsyncMock()
        mock_repo.get_user_asset = AsyncMock(return_value=None)

        with patch("app.modules.assets.service.AssetRepository", return_value=mock_repo):
            response = client.post(
                "/v1/assets/confirm",
                json={
                    "asset_id": str(uuid.uuid4()),
                    "width": 1024,
                    "height": 1024,
                },
                headers=auth_a,
            )

        assert response.status_code == 404
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == "ASSET_NOT_FOUND"


# ─── 10. Cross-user isolation ────────────────────────────────────────────────

class TestAssetsDirectUpload:
    def test_direct_upload_rejects_fake_image(self, client, auth_a):
        response = client.post(
            "/v1/assets/upload",
            data={"type": "original", "width": "64", "height": "64"},
            files={"file": ("fake.png", b"not-an-image", "image/png")},
            headers=auth_a,
        )

        assert response.status_code == 400
        assert response.json()["error"]["code"] == "INVALID_IMAGE_CONTENT"

    @patch("app.modules.assets.service.AssetRepository")
    @patch("app.modules.assets.service.r2_storage")
    def test_direct_upload_stores_parsed_metadata(
        self, mock_r2, mock_asset_repo_cls, client, auth_a, user_a_id
    ):
        asset_id = uuid.uuid4()
        image_bytes = _image_bytes(size=(32, 48), mode="RGBA", image_format="PNG")
        public_url = f"https://cdn.example.com/users/{user_a_id}/original/{asset_id}.png"

        mock_asset = MagicMock()
        mock_asset.id = asset_id
        mock_repo = AsyncMock()
        mock_repo.create_asset = AsyncMock(return_value=mock_asset)
        mock_r2.generate_storage_key.return_value = f"users/{user_a_id}/original/{asset_id}.png"
        mock_r2.upload_bytes.return_value = public_url

        with patch("app.modules.assets.service.AssetRepository", return_value=mock_repo):
            response = client.post(
                "/v1/assets/upload",
                data={"type": "original", "width": "32", "height": "48"},
                files={"file": ("upload.png", image_bytes, "image/png")},
                headers=auth_a,
            )

        assert response.status_code == 200, response.json()
        data = response.json()["data"]
        assert data["asset_id"] == str(asset_id)
        assert data["width"] == 32
        assert data["height"] == 48
        assert data["file_size"] == len(image_bytes)
        create_kwargs = mock_repo.create_asset.call_args.kwargs
        assert create_kwargs["width"] == 32
        assert create_kwargs["height"] == 48
        assert create_kwargs["file_size"] == len(image_bytes)
        assert create_kwargs["checksum"] == hashlib.md5(image_bytes).hexdigest()


class TestAssetsDownload:
    @patch("app.modules.assets.service.AssetRepository")
    @patch("app.modules.assets.service.r2_storage")
    def test_download_returns_owned_asset_bytes(
        self, mock_r2, mock_asset_repo_cls, client, auth_a, user_a_id
    ):
        asset_id = uuid.uuid4()
        mock_asset = MagicMock()
        mock_asset.id = asset_id
        mock_asset.user_id = user_a_id
        mock_asset.storage_key = f"users/{user_a_id}/result/{asset_id}.png"
        mock_asset.mime_type = "image/png"

        mock_repo = AsyncMock()
        mock_repo.get_user_asset = AsyncMock(return_value=mock_asset)
        mock_r2.download_bytes.return_value = b"image-bytes"

        with patch("app.modules.assets.service.AssetRepository", return_value=mock_repo):
            response = client.get(f"/v1/assets/{asset_id}/download", headers=auth_a)

        assert response.status_code == 200
        assert response.content == b"image-bytes"
        assert response.headers["content-type"] == "image/png"
        assert "attachment" in response.headers["content-disposition"]
        mock_r2.download_bytes.assert_called_once_with(mock_asset.storage_key)

    @patch("app.modules.assets.service.AssetRepository")
    def test_download_other_users_asset_returns_404(
        self, mock_asset_repo_cls, client, auth_b
    ):
        asset_id = uuid.uuid4()
        mock_repo = AsyncMock()
        mock_repo.get_user_asset = AsyncMock(return_value=None)

        with patch("app.modules.assets.service.AssetRepository", return_value=mock_repo):
            response = client.get(f"/v1/assets/{asset_id}/download", headers=auth_b)

        assert response.status_code == 404
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == "ASSET_NOT_FOUND"


class TestUserIsolation:
    @patch("app.modules.assets.service.AssetRepository")
    def test_user_cannot_access_other_users_asset(
        self, mock_asset_repo_cls, client, auth_a, auth_b, user_a_id, user_b_id
    ):
        """Asset belonging to user_a returns 404 for user_b."""
        asset_id = uuid.uuid4()
        mock_repo = AsyncMock()
        # Asset belongs to user_a, not user_b
        mock_repo.get_user_asset = AsyncMock(return_value=None)

        with patch("app.modules.assets.service.AssetRepository", return_value=mock_repo):
            response = client.get(f"/v1/assets/{asset_id}", headers=auth_b)

        assert response.status_code == 404
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == "ASSET_NOT_FOUND"

    @patch("app.modules.jobs.service.JobRepository")
    def test_user_cannot_access_other_users_job(
        self, mock_job_repo_cls, client, auth_a, auth_b, user_a_id, user_b_id
    ):
        """Job belonging to user_a returns 404 for user_b."""
        job_id = uuid.uuid4()
        mock_repo = AsyncMock()
        # get_user_job returns None when job belongs to a different user
        mock_repo.get_user_job = AsyncMock(return_value=None)

        with patch("app.modules.jobs.service.JobRepository", return_value=mock_repo):
            response = client.get(f"/v1/jobs/{job_id}", headers=auth_b)

        assert response.status_code == 404
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == "JOB_NOT_FOUND"

    def test_user_get_failed_job_hides_internal_error_details(self, client, auth_a, user_a_id):
        job_id = uuid.uuid4()
        failed_job = mock_job(
            job_id=job_id,
            user_id=user_a_id,
            job_type="text_to_image",
            status="failed",
        )
        failed_job.error_code = "BACKUP_IMAGE_MODEL_API_ERROR"
        failed_job.error_message = "Backup provider request timed out"
        failed_job.extra_metadata = {
            "feature_key": "text_to_image",
            "primary_failed_reason": "OpenAI provider timed out",
            "backup_failed_reason": "Backup provider request timed out",
            "backup_error_code": "BACKUP_IMAGE_MODEL_API_ERROR",
            "prompt_blocks": {"general": {"subject": "cat"}},
        }

        mock_repo = AsyncMock()
        mock_repo.get_user_job = AsyncMock(return_value=failed_job)

        with patch("app.modules.jobs.service.JobRepository", return_value=mock_repo):
            response = client.get(f"/v1/jobs/{job_id}", headers=auth_a)

        assert response.status_code == 200, response.json()
        data = response.json()["data"]
        assert data["status"] == "failed"
        assert data["error_code"] == "MODEL_CONNECTION_FAILED"
        assert data["error_message"] == "由于网络波动，连接至模型失败，请稍后再试"
        assert data["metadata"] == {
            "feature_key": "text_to_image",
            "prompt_blocks": {"general": {"subject": "cat"}},
        }

    def test_user_list_failed_jobs_hides_internal_error_details(self, client, auth_a, user_a_id):
        job_id = uuid.uuid4()
        failed_job = mock_job(
            job_id=job_id,
            user_id=user_a_id,
            job_type="image_to_image",
            status="failed",
        )
        failed_job.error_code = "OPENAI_TIMEOUT"
        failed_job.error_message = "Request timed out after 120 seconds"
        failed_job.extra_metadata = {
            "feature_key": "image_to_image",
            "reference_asset_ids": [str(uuid.uuid4())],
            "backup_failed_reason": "Backup provider request timed out",
        }

        mock_repo = AsyncMock()
        mock_repo.list_user_jobs = AsyncMock(return_value=[failed_job])

        with patch("app.modules.jobs.service.JobRepository", return_value=mock_repo):
            response = client.get("/v1/jobs", headers=auth_a)

        assert response.status_code == 200, response.json()
        job = response.json()["data"]["jobs"][0]
        assert job["error_code"] == "MODEL_CONNECTION_FAILED"
        assert job["error_message"] == "由于网络波动，连接至模型失败，请稍后再试"
        assert job["metadata"] == {
            "feature_key": "image_to_image",
            "reference_asset_ids": failed_job.extra_metadata["reference_asset_ids"],
        }


# ─── 5. Jobs — text-to-image ────────────────────────────────────────────────

class TestTextToImage:
    @patch("app.modules.jobs.service.JobRepository")
    @patch("app.modules.jobs.service.AssetRepository")
    @patch("app.modules.billing.service.BillingRepository")
    @patch("app.modules.jobs.service.BillingService")
    def test_text_to_image_creates_job_and_deducts_billing(
        self,
        mock_billing_svc_cls,
        mock_billing_repo_cls,
        mock_asset_repo_cls,
        mock_job_repo_cls,
        client,
        auth_a,
        user_a_id,
    ):
        """Job is created with billing deducted and Celery task dispatched."""
        job_id = uuid.uuid4()
        task_id = "celery-task-abc123"

        # Mock billing — user has 10 credits, deducts 2
        mock_billing_svc = AsyncMock()
        mock_billing_svc.check_and_consume_for_job = AsyncMock(
            return_value=EntitlementResult(
                total_cost=2,
                used_subscription=False,
                subscription_quota_used=0,
                credits_used=2,
            )
        )
        mock_billing_repo = AsyncMock()
        mock_billing_repo.get_wallet = AsyncMock(return_value=MagicMock(balance=8))

        # Mock job repo
        created_job = mock_job(
            job_id=job_id,
            user_id=user_a_id,
            job_type="text_to_image",
            status="queued",
            cost=2,
            credits_used=2,
        )
        mock_job_repo = AsyncMock()
        mock_job_repo.create_job = AsyncMock(return_value=created_job)
        mock_job_repo.update_status = AsyncMock(return_value=created_job)
        mock_job_repo.log_event = AsyncMock()
        mock_job_repo.attach_asset_to_job = AsyncMock()

        # Mock asset repo (no assets needed for text-to-image)
        mock_asset_repo = AsyncMock()

        with patch("app.modules.jobs.service.JobRepository", return_value=mock_job_repo), \
             patch("app.modules.jobs.service.AssetRepository", return_value=mock_asset_repo), \
             patch("app.modules.jobs.service.BillingService", return_value=mock_billing_svc), \
             patch("app.workers.image_tasks.text_to_image_task") as mock_task:
            mock_task.delay.return_value = MagicMock(id=task_id)

            response = client.post(
                "/v1/jobs/text-to-image",
                json={
                    "prompt": "a beautiful sunset over mountains",
                    "result_count": 1,
                    "quality": "high",
                    "aspect_ratio": "16:9",
                    "image_size": "1792x1024",
                    "output_format": "png",
                    "negative_prompt": "blurry, low quality",
                },
                headers=auth_a,
            )

        assert response.status_code == 201, response.json()
        data = response.json()
        assert data["success"] is True
        assert data["data"]["type"] == "text_to_image"
        assert data["data"]["credits_cost"] == 2
        assert data["data"]["credits_used"] == 2

        # Verify billing was consumed
        mock_billing_svc.check_and_consume_for_job.assert_called_once()
        mock_job_repo.create_job.assert_awaited_once()
        create_kwargs = mock_job_repo.create_job.call_args.kwargs
        assert create_kwargs["subscription_quota_used"] == 0
        assert create_kwargs["credits_used"] == 2

    @patch("app.modules.jobs.service.JobRepository")
    @patch("app.modules.jobs.service.AssetRepository")
    @patch("app.modules.billing.service.BillingRepository")
    @patch("app.modules.jobs.service.BillingService")
    def test_text_to_image_saves_optional_prompt_blocks_metadata(
        self,
        mock_billing_svc_cls,
        mock_billing_repo_cls,
        mock_asset_repo_cls,
        mock_job_repo_cls,
        client,
        auth_a,
        user_a_id,
    ):
        prompt_blocks = {
            "general": {"subject": "cat", "lighting": "soft light"},
            "poster": {"background_only": True},
        }
        created_job = mock_job(
            job_id=uuid.uuid4(),
            user_id=user_a_id,
            job_type="text_to_image",
            status="queued",
        )
        mock_billing_svc = AsyncMock()
        mock_billing_svc.check_and_consume_for_job = AsyncMock(
            return_value=EntitlementResult(
                total_cost=1,
                used_subscription=False,
                subscription_quota_used=0,
                credits_used=1,
            )
        )
        mock_job_repo = AsyncMock()
        mock_job_repo.create_job = AsyncMock(return_value=created_job)
        mock_job_repo.update_status = AsyncMock(return_value=created_job)
        mock_job_repo.log_event = AsyncMock()

        with patch("app.modules.jobs.service.JobRepository", return_value=mock_job_repo), \
             patch("app.modules.jobs.service.BillingService", return_value=mock_billing_svc), \
             patch("app.workers.image_tasks.text_to_image_task") as mock_task:
            mock_task.delay.return_value = MagicMock(id="task-prompt-blocks")

            response = client.post(
                "/v1/jobs/text-to-image",
                json={
                    "prompt": "a cat poster",
                    "prompt_blocks": prompt_blocks,
                    "result_count": 1,
                    "quality": "high",
                },
                headers=auth_a,
            )

        assert response.status_code == 201, response.json()
        create_kwargs = mock_job_repo.create_job.call_args.kwargs
        assert create_kwargs["metadata"]["prompt_blocks"] == prompt_blocks


class TestImageToImage:
    def _billing_service(self):
        mock_billing_svc = AsyncMock()
        mock_billing_svc.check_and_consume_for_job = AsyncMock(
            return_value=EntitlementResult(
                total_cost=1,
                used_subscription=False,
                subscription_quota_used=0,
                credits_used=1,
            )
        )
        return mock_billing_svc

    def test_image_to_image_accepts_up_to_four_references(self, client, auth_a, user_a_id):
        asset_ids = [uuid.uuid4() for _ in range(4)]
        job_id = uuid.uuid4()
        task_id = "task-multi-ref"

        created_job = mock_job(
            job_id=job_id,
            user_id=user_a_id,
            job_type="image_to_image",
            status="queued",
            cost=1,
            credits_used=1,
        )
        mock_job_repo = AsyncMock()
        mock_job_repo.create_job = AsyncMock(return_value=created_job)
        mock_job_repo.attach_asset_to_job = AsyncMock()
        mock_job_repo.update_status = AsyncMock(return_value=created_job)
        mock_job_repo.log_event = AsyncMock()

        mock_asset_repo = AsyncMock()
        mock_asset_repo.list_visible_by_ids = AsyncMock(
            return_value=[
                mock_asset(
                    asset_id=asset_id,
                    user_id=user_a_id,
                    type_="reference",
                    public_url=f"https://cdn.test/{asset_id}.png",
                )
                for asset_id in asset_ids
            ]
        )

        with patch("app.modules.jobs.service.JobRepository", return_value=mock_job_repo), \
             patch("app.modules.jobs.service.AssetRepository", return_value=mock_asset_repo), \
             patch("app.modules.jobs.service.BillingService", return_value=self._billing_service()) as billing_cls, \
             patch("app.workers.image_tasks.image_to_image_task") as mock_task:
            mock_billing = billing_cls.return_value
            mock_task.delay.return_value = MagicMock(id=task_id)

            response = client.post(
                "/v1/jobs/image-to-image",
                json={
                    "prompt": "combine these references",
                    "feature_key": "reference_image",
                    "reference_asset_ids": [str(asset_id) for asset_id in asset_ids],
                    "result_count": 1,
                    "quality": "standard",
                },
                headers=auth_a,
            )

        assert response.status_code == 201, response.json()
        assert mock_job_repo.attach_asset_to_job.await_count == 4
        create_kwargs = mock_job_repo.create_job.call_args.kwargs
        assert create_kwargs["metadata"]["feature_key"] == "reference_image"
        assert create_kwargs["metadata"]["reference_asset_ids"] == [
            str(asset_id) for asset_id in asset_ids
        ]
        mock_billing.check_and_consume_for_job.assert_awaited_once()
        billing_kwargs = mock_billing.check_and_consume_for_job.call_args.args
        assert billing_kwargs[1] == "image_to_image"
        assert billing_kwargs[4] == "reference_image"
        mock_task.delay.assert_called_once()
        assert mock_task.delay.call_args.args[1] == [str(asset_id) for asset_id in asset_ids]

    def test_image_to_image_saves_optional_prompt_blocks_metadata(self, client, auth_a, user_a_id):
        asset_id = uuid.uuid4()
        prompt_blocks = {
            "image_to_image": {
                "edit_goal": "make it cinematic",
                "keep_unchanged": "main subject",
            }
        }
        created_job = mock_job(
            job_id=uuid.uuid4(),
            user_id=user_a_id,
            job_type="image_to_image",
            status="queued",
            cost=1,
            credits_used=1,
        )
        mock_job_repo = AsyncMock()
        mock_job_repo.create_job = AsyncMock(return_value=created_job)
        mock_job_repo.attach_asset_to_job = AsyncMock()
        mock_job_repo.update_status = AsyncMock(return_value=created_job)
        mock_job_repo.log_event = AsyncMock()

        mock_asset_repo = AsyncMock()
        mock_asset_repo.list_visible_by_ids = AsyncMock(
            return_value=[
                mock_asset(
                    asset_id=asset_id,
                    user_id=user_a_id,
                    type_="reference",
                    public_url=f"https://cdn.test/{asset_id}.png",
                )
            ]
        )

        with patch("app.modules.jobs.service.JobRepository", return_value=mock_job_repo), \
             patch("app.modules.jobs.service.AssetRepository", return_value=mock_asset_repo), \
             patch("app.modules.jobs.service.BillingService", return_value=self._billing_service()), \
             patch("app.workers.image_tasks.image_to_image_task") as mock_task:
            mock_task.delay.return_value = MagicMock(id="task-image-prompt-blocks")

            response = client.post(
                "/v1/jobs/image-to-image",
                json={
                    "prompt": "cinematic update",
                    "prompt_blocks": prompt_blocks,
                    "reference_asset_ids": [str(asset_id)],
                    "result_count": 1,
                    "quality": "standard",
                },
                headers=auth_a,
            )

        assert response.status_code == 201, response.json()
        create_kwargs = mock_job_repo.create_job.call_args.kwargs
        assert create_kwargs["metadata"]["prompt_blocks"] == prompt_blocks
        assert create_kwargs["metadata"]["reference_asset_ids"] == [str(asset_id)]

    def test_image_to_image_rejects_more_than_four_references(self, client, auth_a):
        response = client.post(
            "/v1/jobs/image-to-image",
            json={
                "prompt": "too many references",
                "reference_asset_ids": [str(uuid.uuid4()) for _ in range(5)],
            },
            headers=auth_a,
        )

        assert response.status_code == 422


class TestOldPhotoRestore:
    def _billing_service(self):
        mock_billing_svc = AsyncMock()
        mock_billing_svc.check_and_consume_for_job = AsyncMock(
            return_value=EntitlementResult(
                total_cost=2,
                used_subscription=False,
                subscription_quota_used=0,
                credits_used=2,
            )
        )
        return mock_billing_svc

    def test_old_photo_restore_injects_default_prompt_and_feature_key(
        self,
        client,
        auth_a,
        user_a_id,
    ):
        asset_id = uuid.uuid4()
        job_id = uuid.uuid4()
        task_id = "task-old-photo"
        created_job = mock_job(
            job_id=job_id,
            user_id=user_a_id,
            job_type="old_photo_restore",
            status="queued",
            cost=2,
            credits_used=2,
        )

        async def create_job(**kwargs):
            created_job.prompt = kwargs["prompt"]
            created_job.extra_metadata = kwargs.get("metadata")
            created_job.credits_cost = kwargs["credits_cost"]
            created_job.credits_used = kwargs["credits_used"]
            return created_job

        mock_job_repo = AsyncMock()
        mock_job_repo.create_job = AsyncMock(side_effect=create_job)
        mock_job_repo.attach_asset_to_job = AsyncMock()
        mock_job_repo.update_status = AsyncMock(return_value=created_job)
        mock_job_repo.log_event = AsyncMock()

        mock_asset_repo = AsyncMock()
        mock_asset_repo.list_visible_by_ids = AsyncMock(
            return_value=[
                mock_asset(
                    asset_id=asset_id,
                    user_id=user_a_id,
                    type_="reference",
                    public_url=f"https://cdn.test/{asset_id}.png",
                )
            ]
        )

        with patch("app.modules.jobs.service.JobRepository", return_value=mock_job_repo), \
             patch("app.modules.jobs.service.AssetRepository", return_value=mock_asset_repo), \
             patch("app.modules.jobs.service.BillingService", return_value=self._billing_service()) as billing_cls, \
             patch("app.workers.image_tasks.image_to_image_task") as mock_task:
            mock_billing = billing_cls.return_value
            mock_task.delay.return_value = MagicMock(id=task_id)

            response = client.post(
                "/v1/jobs/old-photo-restore",
                json={"image_asset_id": str(asset_id)},
                headers=auth_a,
            )

        assert response.status_code == 201, response.json()
        data = response.json()["data"]
        assert data["type"] == "old_photo_restore"
        assert "高清修复与自然彩色化" in data["prompt"]
        assert data["metadata"]["feature_key"] == "old_photo_restore"
        assert data["metadata"]["feature_name"] == "老照片修复"
        assert data["metadata"]["default_prompt_injected"] is True
        assert data["metadata"]["image_asset_id"] == str(asset_id)
        mock_billing.check_and_consume_for_job.assert_awaited_once()
        billing_args = mock_billing.check_and_consume_for_job.call_args.args
        assert billing_args[1] == "old_photo_restore"
        assert billing_args[4] == "old_photo_restore"
        mock_job_repo.attach_asset_to_job.assert_awaited_once_with(
            job_id=job_id,
            asset_id=asset_id,
            role="reference",
            sort_order=0,
        )
        mock_task.delay.assert_called_once()
        assert mock_task.delay.call_args.args[1] == [str(asset_id)]
        assert "高清修复与自然彩色化" in mock_task.delay.call_args.kwargs["prompt"]
        assert mock_task.delay.call_args.kwargs["reference_strength"] == 1.0

    def test_old_photo_restore_uses_admin_configured_prompt(
        self,
        client,
        auth_a,
        user_a_id,
    ):
        asset_id = uuid.uuid4()
        job_id = uuid.uuid4()
        task_id = "task-old-photo-custom"
        configured_prompt = "修复老照片，保留人物身份，只做清晰化和柔和上色。"
        created_job = mock_job(
            job_id=job_id,
            user_id=user_a_id,
            job_type="old_photo_restore",
            status="queued",
            cost=2,
            credits_used=2,
        )

        async def create_job(**kwargs):
            created_job.prompt = kwargs["prompt"]
            created_job.extra_metadata = kwargs.get("metadata")
            created_job.credits_cost = kwargs["credits_cost"]
            created_job.credits_used = kwargs["credits_used"]
            return created_job

        mock_job_repo = AsyncMock()
        mock_job_repo.create_job = AsyncMock(side_effect=create_job)
        mock_job_repo.attach_asset_to_job = AsyncMock()
        mock_job_repo.update_status = AsyncMock(return_value=created_job)
        mock_job_repo.log_event = AsyncMock()

        mock_asset_repo = AsyncMock()
        mock_asset_repo.list_visible_by_ids = AsyncMock(
            return_value=[
                mock_asset(
                    asset_id=asset_id,
                    user_id=user_a_id,
                    type_="reference",
                    public_url=f"https://cdn.test/{asset_id}.png",
                )
            ]
        )

        with patch("app.modules.jobs.service.JobRepository", return_value=mock_job_repo), \
             patch("app.modules.jobs.service.AssetRepository", return_value=mock_asset_repo), \
             patch("app.modules.jobs.service.BillingService", return_value=self._billing_service()), \
             patch(
                 "app.modules.jobs.service.JobService._get_old_photo_restore_prompt",
                 new_callable=AsyncMock,
                 return_value=configured_prompt,
             ) as mock_get_prompt, \
             patch("app.workers.image_tasks.image_to_image_task") as mock_task:
            mock_task.delay.return_value = MagicMock(id=task_id)

            response = client.post(
                "/v1/jobs/old-photo-restore",
                json={"image_asset_id": str(asset_id)},
                headers=auth_a,
            )

        assert response.status_code == 201, response.json()
        data = response.json()["data"]
        assert data["prompt"] == configured_prompt
        assert data["metadata"]["prompt_source"] == "admin_config"
        mock_get_prompt.assert_awaited_once()
        assert mock_task.delay.call_args.kwargs["prompt"] == configured_prompt

    def test_old_photo_restore_rejects_missing_upload(self, client, auth_a, user_a_id):
        asset_id = uuid.uuid4()
        mock_asset_repo = AsyncMock()
        mock_asset_repo.list_visible_by_ids = AsyncMock(
            return_value=[
                mock_asset(
                    asset_id=asset_id,
                    user_id=user_a_id,
                    type_="reference",
                    public_url=None,
                )
            ]
        )

        with patch("app.modules.jobs.service.AssetRepository", return_value=mock_asset_repo):
            response = client.post(
                "/v1/jobs/old-photo-restore",
                json={"image_asset_id": str(asset_id)},
                headers=auth_a,
            )

        assert response.status_code == 400
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"

    def test_old_photo_restore_disabled_returns_feature_disabled(
        self,
        client,
        auth_a,
        user_a_id,
    ):
        from app.core.exceptions import AppException, FEATURE_DISABLED

        asset_id = uuid.uuid4()
        mock_billing_svc = AsyncMock()
        mock_billing_svc.check_and_consume_for_job = AsyncMock(
            side_effect=AppException(
                FEATURE_DISABLED,
                "该功能暂未开放",
                status_code=403,
            )
        )
        mock_asset_repo = AsyncMock()
        mock_asset_repo.list_visible_by_ids = AsyncMock(
            return_value=[
                mock_asset(
                    asset_id=asset_id,
                    user_id=user_a_id,
                    type_="reference",
                    public_url=f"https://cdn.test/{asset_id}.png",
                )
            ]
        )

        with patch("app.modules.jobs.service.AssetRepository", return_value=mock_asset_repo), \
             patch("app.modules.jobs.service.BillingService", return_value=mock_billing_svc):
            response = client.post(
                "/v1/jobs/old-photo-restore",
                json={"image_asset_id": str(asset_id)},
                headers=auth_a,
            )

        assert response.status_code == 403
        data = response.json()
        assert data["error"]["code"] == "FEATURE_DISABLED"
        assert data["error"]["message"] == "该功能暂未开放"


# ─── 6. Jobs — edit_image ───────────────────────────────────────────────────

class TestMultiImageFusionDisabled:
    @patch("app.modules.jobs.router.BillingService")
    def test_create_multi_image_fusion_returns_disabled_message(
        self,
        mock_billing_svc_cls,
        client,
        auth_a,
    ):
        mock_billing_svc = AsyncMock()
        mock_billing_svc.get_job_cost = AsyncMock(return_value=MagicMock(enabled=False))
        mock_billing_svc_cls.return_value = mock_billing_svc

        response = client.post(
            "/v1/jobs/multi-image-fusion",
            json={
                "reference_asset_ids": [str(uuid.uuid4()), str(uuid.uuid4())],
                "prompt": "blend these images",
            },
            headers=auth_a,
        )

        assert response.status_code == 403
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == "FEATURE_DISABLED"
        assert data["error"]["message"] == "该功能暂未开放"
        mock_billing_svc.get_job_cost.assert_awaited_once_with("multi_image_fusion")


class TestEditImage:
    def _asset(self, asset_id, user_id, *, type_="original", mime_type="image/png", file_size=1024):
        asset = mock_asset(asset_id=asset_id, user_id=user_id, type_=type_, public_url=f"https://cdn.test/{asset_id}.png")
        asset.mime_type = mime_type
        asset.file_size = file_size
        return asset

    def _billing_service(self):
        mock_billing_svc = AsyncMock()
        mock_billing_svc.check_and_consume_for_job = AsyncMock(
            return_value=EntitlementResult(
                total_cost=1,
                used_subscription=False,
                subscription_quota_used=0,
                credits_used=1,
            )
        )
        return mock_billing_svc

    def test_edit_image_requires_auth(self, client):
        response = client.post(
            "/v1/jobs/edit-image",
            json={
                "prompt": "make the sky blue",
                "image_asset_id": str(uuid.uuid4()),
                "mask_asset_id": str(uuid.uuid4()),
            },
        )

        assert response.status_code == 401

    def test_edit_image_requires_existing_owned_assets(self, client, auth_a, user_a_id):
        """edit_image fails with 400 if assets are missing or invisible."""
        original_id = uuid.uuid4()
        mask_id = uuid.uuid4()

        mock_asset_repo = AsyncMock()
        mock_asset_repo.list_visible_by_ids = AsyncMock(return_value=[])
        mock_job_repo = AsyncMock()

        with _authenticated_as(user_a_id), \
             patch("app.modules.jobs.service.JobRepository", return_value=mock_job_repo), \
             patch("app.modules.jobs.service.AssetRepository", return_value=mock_asset_repo), \
             patch("app.modules.jobs.service.BillingService"):
            response = client.post(
                "/v1/jobs/edit-image",
                json={
                    "prompt": "make the sky blue",
                    "original_asset_id": str(original_id),
                    "mask_asset_id": str(mask_id),
                    "result_count": 1,
                    "quality": "standard",
                },
                headers=auth_a,
            )

        assert response.status_code == 400, response.json()
        data = response.json()
        assert data["success"] is False
        assert "VALIDATION_ERROR" in data["error"]["code"]

    def test_edit_image_rejects_other_users_image_asset(self, client, auth_a, user_a_id, user_b_id):
        original_id = uuid.uuid4()
        mask_id = uuid.uuid4()
        original = self._asset(original_id, user_b_id, type_="original")
        mask = self._asset(mask_id, user_a_id, type_="mask")
        mock_asset_repo = AsyncMock()
        mock_asset_repo.list_visible_by_ids = AsyncMock(return_value=[original, mask])

        with _authenticated_as(user_a_id), \
             patch("app.modules.jobs.service.AssetRepository", return_value=mock_asset_repo):
            response = client.post(
                "/v1/jobs/edit-image",
                json={
                    "prompt": "make the sky blue",
                    "image_asset_id": str(original_id),
                    "mask_asset_id": str(mask_id),
                },
                headers=auth_a,
            )

        assert response.status_code == 400
        assert "not owned" in response.json()["error"]["message"]

    def test_edit_image_rejects_other_users_mask_asset(self, client, auth_a, user_a_id, user_b_id):
        original_id = uuid.uuid4()
        mask_id = uuid.uuid4()
        original = self._asset(original_id, user_a_id, type_="original")
        mask = self._asset(mask_id, user_b_id, type_="mask")
        mock_asset_repo = AsyncMock()
        mock_asset_repo.list_visible_by_ids = AsyncMock(return_value=[original, mask])

        with _authenticated_as(user_a_id), \
             patch("app.modules.jobs.service.AssetRepository", return_value=mock_asset_repo):
            response = client.post(
                "/v1/jobs/edit-image",
                json={
                    "prompt": "make the sky blue",
                    "image_asset_id": str(original_id),
                    "mask_asset_id": str(mask_id),
                },
                headers=auth_a,
            )

        assert response.status_code == 400
        assert "not owned" in response.json()["error"]["message"]

    def test_edit_image_rejects_non_png_mask(self, client, auth_a, user_a_id):
        original_id = uuid.uuid4()
        mask_id = uuid.uuid4()
        original = self._asset(original_id, user_a_id, type_="original")
        mask = self._asset(mask_id, user_a_id, type_="mask", mime_type="image/jpeg")
        mock_asset_repo = AsyncMock()
        mock_asset_repo.list_visible_by_ids = AsyncMock(return_value=[original, mask])

        with _authenticated_as(user_a_id), \
             patch("app.modules.jobs.service.AssetRepository", return_value=mock_asset_repo), \
             patch("app.modules.jobs.service.r2_storage") as mock_r2:
            response = client.post(
                "/v1/jobs/edit-image",
                json={
                    "prompt": "make the sky blue",
                    "image_asset_id": str(original_id),
                    "mask_asset_id": str(mask_id),
                },
                headers=auth_a,
            )

        assert response.status_code == 400
        assert "PNG" in response.json()["error"]["message"]
        mock_r2.download_bytes.assert_not_called()

    def test_edit_image_rejects_mask_without_alpha(self, client, auth_a, user_a_id):
        original_id = uuid.uuid4()
        mask_id = uuid.uuid4()
        original_bytes = _image_bytes(size=(64, 64), mode="RGBA", image_format="PNG")
        mask_bytes = _image_bytes(size=(64, 64), mode="RGB", image_format="PNG")
        original = self._asset(original_id, user_a_id, type_="original", file_size=len(original_bytes))
        mask = self._asset(mask_id, user_a_id, type_="mask", file_size=len(mask_bytes))
        mock_asset_repo = AsyncMock()
        mock_asset_repo.list_visible_by_ids = AsyncMock(return_value=[original, mask])

        with _authenticated_as(user_a_id), \
             patch("app.modules.jobs.service.AssetRepository", return_value=mock_asset_repo), \
             patch("app.modules.jobs.service.r2_storage") as mock_r2:
            mock_r2.download_bytes.side_effect = [original_bytes, mask_bytes]
            response = client.post(
                "/v1/jobs/edit-image",
                json={
                    "prompt": "make the sky blue",
                    "image_asset_id": str(original_id),
                    "mask_asset_id": str(mask_id),
                },
                headers=auth_a,
            )

        assert response.status_code == 400
        assert "alpha" in response.json()["error"]["message"]

    def test_edit_image_rejects_mismatched_mask_dimensions(self, client, auth_a, user_a_id):
        original_id = uuid.uuid4()
        mask_id = uuid.uuid4()
        original_bytes = _image_bytes(size=(64, 64), mode="RGBA", image_format="PNG")
        mask_bytes = _image_bytes(size=(32, 64), mode="RGBA", image_format="PNG")
        original = self._asset(original_id, user_a_id, type_="original", file_size=len(original_bytes))
        mask = self._asset(mask_id, user_a_id, type_="mask", file_size=len(mask_bytes))
        mock_asset_repo = AsyncMock()
        mock_asset_repo.list_visible_by_ids = AsyncMock(return_value=[original, mask])

        with _authenticated_as(user_a_id), \
             patch("app.modules.jobs.service.AssetRepository", return_value=mock_asset_repo), \
             patch("app.modules.jobs.service.r2_storage") as mock_r2:
            mock_r2.download_bytes.side_effect = [original_bytes, mask_bytes]
            response = client.post(
                "/v1/jobs/edit-image",
                json={
                    "prompt": "make the sky blue",
                    "image_asset_id": str(original_id),
                    "mask_asset_id": str(mask_id),
                },
                headers=auth_a,
            )

        assert response.status_code == 400
        assert "dimensions" in response.json()["error"]["message"]

    def test_edit_image_succeeds_with_valid_image_and_mask(self, client, auth_a, user_a_id):
        """edit_image succeeds when user owns valid original and RGBA PNG mask assets."""
        original_id = uuid.uuid4()
        mask_id = uuid.uuid4()
        job_id = uuid.uuid4()
        task_id = "celery-task-edit-456"
        original_bytes = _image_bytes(size=(64, 64), mode="RGBA", image_format="PNG")
        mask_bytes = _image_bytes(size=(64, 64), mode="RGBA", image_format="PNG")

        mock_asset_repo = AsyncMock()
        mock_asset_repo.list_visible_by_ids = AsyncMock(
            return_value=[
                self._asset(original_id, user_a_id, type_="original", file_size=len(original_bytes)),
                self._asset(mask_id, user_a_id, type_="mask", file_size=len(mask_bytes)),
            ]
        )

        created_job = mock_job(
            job_id=job_id,
            user_id=user_a_id,
            job_type="edit_image",
            status="queued",
        )
        mock_job_repo = AsyncMock()

        async def create_job(**kwargs):
            created_job.extra_metadata = kwargs.get("metadata")
            created_job.image_size = kwargs.get("image_size")
            created_job.quality = kwargs.get("quality")
            created_job.output_format = kwargs.get("output_format")
            created_job.credits_cost = kwargs.get("credits_cost")
            created_job.subscription_quota_used = kwargs.get("subscription_quota_used")
            created_job.credits_used = kwargs.get("credits_used")
            return created_job

        mock_job_repo.create_job = AsyncMock(side_effect=create_job)
        mock_job_repo.update_status = AsyncMock(return_value=created_job)
        mock_job_repo.log_event = AsyncMock()
        mock_job_repo.attach_asset_to_job = AsyncMock()

        with _authenticated_as(user_a_id), \
             patch("app.modules.jobs.service.JobRepository", return_value=mock_job_repo), \
             patch("app.modules.jobs.service.AssetRepository", return_value=mock_asset_repo), \
             patch("app.modules.jobs.service.BillingService", return_value=self._billing_service()), \
             patch("app.modules.jobs.service.r2_storage") as mock_r2, \
             patch("app.workers.image_tasks.edit_image_task") as mock_task:
            mock_task.delay.return_value = MagicMock(id=task_id)
            mock_r2.download_bytes.side_effect = [original_bytes, mask_bytes]

            response = client.post(
                "/v1/jobs/edit-image",
                json={
                    "prompt": "make the sky blue",
                    "image_asset_id": str(original_id),
                    "mask_asset_id": str(mask_id),
                    "result_count": 1,
                    "quality": "medium",
                    "size": "auto",
                    "output_format": "png",
                },
                headers=auth_a,
            )

        assert response.status_code == 201, response.json()
        data = response.json()
        assert data["success"] is True
        assert data["data"]["type"] == "edit_image"
        assert data["data"]["metadata"]["image_asset_id"] == str(original_id)
        assert data["data"]["metadata"]["mask_asset_id"] == str(mask_id)
        assert data["data"]["metadata"]["edit_mode"] == "brush_mask"
        assert data["data"]["metadata"]["quality"] == "medium"
        assert data["data"]["metadata"]["size"] == "auto"
        assert data["data"]["metadata"]["validation"]["mask_mode"] == "RGBA"
        mock_job_repo.attach_asset_to_job.assert_any_await(
            job_id=job_id,
            asset_id=original_id,
            role="input_image",
            sort_order=0,
        )
        mock_job_repo.attach_asset_to_job.assert_any_await(
            job_id=job_id,
            asset_id=mask_id,
            role="input_mask",
            sort_order=1,
        )
        mock_task.delay.assert_called_once()


# ─── 7. Insufficient credits ─────────────────────────────────────────────────

class TestInsufficientCredits:
    @patch("app.modules.jobs.service.JobRepository")
    @patch("app.modules.jobs.service.AssetRepository")
    @patch("app.modules.billing.service.BillingService")
    def test_text_to_image_rejected_when_no_credits(
        self,
        mock_billing_svc_cls,
        mock_asset_repo_cls,
        mock_job_repo_cls,
        client,
        auth_a,
        user_a_id,
    ):
        """Returns 402 when user has no subscription quota and no credits."""
        from app.core.exceptions import AppException, INSUFFICIENT_CREDITS

        mock_billing_svc = AsyncMock()
        mock_billing_svc.check_and_consume_for_job = AsyncMock(
            side_effect=AppException(
                INSUFFICIENT_CREDITS,
                "Insufficient entitlements: need 2 credits, have 0",
                status_code=402,
            )
        )

        with patch("app.modules.jobs.service.JobRepository"), \
             patch("app.modules.jobs.service.AssetRepository"), \
             patch("app.modules.jobs.service.BillingService", return_value=mock_billing_svc):
            response = client.post(
                "/v1/jobs/text-to-image",
                json={
                    "prompt": "a cat",
                    "result_count": 1,
                    "quality": "high",
                },
                headers=auth_a,
            )

        assert response.status_code == 402
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == "INSUFFICIENT_CREDITS"


# ─── 8. Correct billing deduction ───────────────────────────────────────────

class TestBillingDeduction:
    @patch("app.modules.jobs.service.JobRepository")
    @patch("app.modules.jobs.service.AssetRepository")
    @patch("app.modules.billing.service.BillingService")
    def test_subscription_quota_used_when_available(
        self,
        mock_billing_svc_cls,
        mock_asset_repo_cls,
        mock_job_repo_cls,
        client,
        auth_a,
        user_a_id,
    ):
        """Subscription quota is deducted before credits when user has active subscription."""
        job_id = uuid.uuid4()
        task_id = "celery-task-sub-789"

        mock_billing_svc = AsyncMock()
        mock_billing_svc.check_and_consume_for_job = AsyncMock(
            return_value=EntitlementResult(
                total_cost=2,
                used_subscription=True,
                subscription_quota_used=2,
                credits_used=0,
            )
        )

        created_job = mock_job(
            job_id=job_id,
            user_id=user_a_id,
            job_type="text_to_image",
            status="queued",
            cost=2,
            sub_quota=2,
            credits_used=0,
        )
        mock_job_repo = AsyncMock()
        mock_job_repo.create_job = AsyncMock(return_value=created_job)
        mock_job_repo.update_status = AsyncMock(return_value=created_job)
        mock_job_repo.log_event = AsyncMock()

        mock_asset_repo = AsyncMock()

        with patch("app.modules.jobs.service.JobRepository", return_value=mock_job_repo), \
             patch("app.modules.jobs.service.AssetRepository", return_value=mock_asset_repo), \
             patch("app.modules.jobs.service.BillingService", return_value=mock_billing_svc), \
             patch("app.workers.image_tasks.text_to_image_task") as mock_task:
            mock_task.delay.return_value = MagicMock(id=task_id)

            response = client.post(
                "/v1/jobs/text-to-image",
                json={"prompt": "a dog", "result_count": 1, "quality": "high"},
                headers=auth_a,
            )

        assert response.status_code == 201, response.json()
        data = response.json()
        assert data["data"]["subscription_quota_used"] == 2
        assert data["data"]["credits_used"] == 0

    @patch("app.modules.jobs.service.JobRepository")
    @patch("app.modules.jobs.service.AssetRepository")
    @patch("app.modules.billing.service.BillingService")
    def test_credits_used_when_no_subscription(
        self,
        mock_billing_svc_cls,
        mock_asset_repo_cls,
        mock_job_repo_cls,
        client,
        auth_a,
        user_a_id,
    ):
        """Credits are deducted when no subscription quota is available."""
        job_id = uuid.uuid4()
        task_id = "celery-task-credit-999"

        mock_billing_svc = AsyncMock()
        mock_billing_svc.check_and_consume_for_job = AsyncMock(
            return_value=EntitlementResult(
                total_cost=4,
                used_subscription=False,
                subscription_quota_used=0,
                credits_used=4,
            )
        )

        created_job = mock_job(
            job_id=job_id,
            user_id=user_a_id,
            job_type="text_to_image",
            status="queued",
            cost=4,
            sub_quota=0,
            credits_used=4,
        )
        mock_job_repo = AsyncMock()
        mock_job_repo.create_job = AsyncMock(return_value=created_job)
        mock_job_repo.update_status = AsyncMock(return_value=created_job)
        mock_job_repo.log_event = AsyncMock()

        mock_asset_repo = AsyncMock()

        with patch("app.modules.jobs.service.JobRepository", return_value=mock_job_repo), \
             patch("app.modules.jobs.service.AssetRepository", return_value=mock_asset_repo), \
             patch("app.modules.jobs.service.BillingService", return_value=mock_billing_svc), \
             patch("app.workers.image_tasks.text_to_image_task") as mock_task:
            mock_task.delay.return_value = MagicMock(id=task_id)

            response = client.post(
                "/v1/jobs/text-to-image",
                json={
                    "prompt": "a forest",
                    "result_count": 2,   # 2 images = 2 credits × 2 (high quality) = 4
                    "quality": "high",
                },
                headers=auth_a,
            )

        assert response.status_code == 201, response.json()
        data = response.json()
        assert data["data"]["credits_used"] == 4
        assert data["data"]["subscription_quota_used"] == 0


# ─── 9. Job failure → refund ────────────────────────────────────────────────

class TestJobFailureRefund:
    @patch("app.modules.jobs.service.JobRepository")
    @patch("app.modules.jobs.service.AssetRepository")
    @patch("app.modules.billing.service.BillingService")
    def test_cancel_refunds_billed_job(
        self,
        mock_billing_svc_cls,
        mock_asset_repo_cls,
        mock_job_repo_cls,
        client,
        auth_a,
        user_a_id,
    ):
        """Cancelling a queued job triggers a refund."""
        job_id = uuid.uuid4()

        # Original job state before cancel
        pending_job = mock_job(
            job_id=job_id,
            user_id=user_a_id,
            job_type="text_to_image",
            status="queued",
            cost=2,
            credits_used=2,
        )
        # Refunded job state after cancel
        canceled_job = mock_job(
            job_id=job_id,
            user_id=user_a_id,
            job_type="text_to_image",
            status="canceled",
            cost=2,
            credits_used=2,
        )

        mock_job_repo = AsyncMock()
        async def get_user_job(*args, **kwargs):
            return pending_job

        mock_job_repo.get_user_job = AsyncMock(side_effect=get_user_job)
        mock_job_repo.update_status = AsyncMock(return_value=canceled_job)
        mock_job_repo.log_event = AsyncMock()

        mock_billing_svc = AsyncMock()
        mock_billing_svc.refund_for_failed_job = AsyncMock(
            return_value=EntitlementResult(
                total_cost=0,
                used_subscription=False,
                subscription_quota_used=0,
                credits_used=2,
            )
        )

        mock_asset_repo = AsyncMock()

        with patch("app.modules.jobs.service.JobRepository", return_value=mock_job_repo), \
             patch("app.modules.jobs.service.AssetRepository", return_value=mock_asset_repo), \
             patch("app.modules.jobs.service.BillingService", return_value=mock_billing_svc):
            response = client.post(f"/v1/jobs/{job_id}/cancel", headers=auth_a)

        assert response.status_code == 200, response.json()
        mock_billing_svc.refund_for_failed_job.assert_called_once_with(
            user_id=user_a_id,
            job_id=job_id,
            job_subscription_quota_used=0,
            job_credits_used=2,
            job_type="text_to_image",
            feature_key=None,
        )

    @patch("app.modules.jobs.service.JobRepository")
    @patch("app.modules.jobs.service.AssetRepository")
    @patch("app.modules.billing.service.BillingService")
    def test_cancel_already_succeeded_job_does_not_refund(
        self,
        mock_billing_svc_cls,
        mock_asset_repo_cls,
        mock_job_repo_cls,
        client,
        auth_a,
        user_a_id,
    ):
        """Cancelling an already-succeeded job returns without refunding."""
        job_id = uuid.uuid4()
        succeeded_job = mock_job(
            job_id=job_id,
            user_id=user_a_id,
            job_type="text_to_image",
            status="succeeded",
        )

        mock_job_repo = AsyncMock()
        async def get_user_job(*args, **kwargs):
            return succeeded_job

        mock_job_repo.get_user_job = AsyncMock(side_effect=get_user_job)

        mock_billing_svc = AsyncMock()

        with patch("app.modules.jobs.service.JobRepository", return_value=mock_job_repo), \
             patch("app.modules.jobs.service.AssetRepository"), \
             patch("app.modules.jobs.service.BillingService", return_value=mock_billing_svc):
            response = client.post(f"/v1/jobs/{job_id}/cancel", headers=auth_a)

        assert response.status_code == 200
        mock_billing_svc.refund_for_failed_job.assert_not_called()


class TestFeatureCreditConfigRoutes:
    @patch("app.modules.jobs.router.BillingService")
    def test_multi_image_fusion_uses_feature_config_disabled_message(
        self,
        mock_billing_svc_cls,
        client,
        auth_a,
    ):
        mock_billing_svc = AsyncMock()
        mock_billing_svc.get_job_cost = AsyncMock(
            return_value=MagicMock(enabled=False)
        )
        mock_billing_svc_cls.return_value = mock_billing_svc

        response = client.post("/v1/jobs/multi-image-fusion", headers=auth_a)

        assert response.status_code == 403
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == "FEATURE_DISABLED"
        assert data["error"]["message"] == "该功能暂未开放"
        mock_billing_svc.get_job_cost.assert_awaited_once_with("multi_image_fusion")


# ─── Bonus: estimate-cost ────────────────────────────────────────────────────

class TestEstimateCost:
    @patch("app.modules.jobs.router.BillingService")
    def test_estimate_cost_text_to_image(self, mock_billing_svc_cls, client):
        mock_billing_svc = AsyncMock()
        mock_billing_svc.get_job_cost = AsyncMock(
            return_value=MagicMock(
                feature_key="text_to_image",
                feature_name="文生图",
                total_cost=1,
                enabled=True,
            )
        )
        mock_billing_svc_cls.return_value = mock_billing_svc

        response = client.get("/v1/jobs/estimate-cost?type=text_to_image&result_count=1&quality=high")
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["feature_key"] == "text_to_image"
        assert data["data"]["feature_name"] == "文生图"
        assert data["data"]["estimated_cost"] == 1
        assert data["data"]["enabled"] is True
        mock_billing_svc.get_job_cost.assert_awaited_once_with("text_to_image", 1, "high")

    @patch("app.modules.jobs.router.BillingService")
    def test_estimate_cost_old_photo_restore(self, mock_billing_svc_cls, client):
        mock_billing_svc = AsyncMock()
        mock_billing_svc.get_job_cost = AsyncMock(
            return_value=MagicMock(
                feature_key="old_photo_restore",
                feature_name="老照片修复",
                total_cost=2,
                enabled=True,
            )
        )
        mock_billing_svc_cls.return_value = mock_billing_svc

        response = client.get("/v1/jobs/estimate-cost?type=old_photo_restore")
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["feature_key"] == "old_photo_restore"
        assert data["feature_name"] == "老照片修复"
        assert data["estimated_cost"] == 2

    @patch("app.modules.jobs.router.BillingService")
    def test_estimate_cost_multi_image_fusion(self, mock_billing_svc_cls, client):
        mock_billing_svc = AsyncMock()
        mock_billing_svc.get_job_cost = AsyncMock(
            return_value=MagicMock(
                feature_key="image_fusion",
                feature_name="多图融合",
                total_cost=2,
                enabled=False,
            )
        )
        mock_billing_svc_cls.return_value = mock_billing_svc

        response = client.get("/v1/jobs/estimate-cost?type=multi_image_fusion&result_count=2&quality=high")
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["feature_key"] == "image_fusion"
        assert data["estimated_cost"] == 2
        assert data["enabled"] is False

    @patch("app.modules.jobs.router.BillingService")
    def test_estimate_cost_invalid_type(self, mock_billing_svc_cls, client):
        mock_billing_svc = AsyncMock()
        mock_billing_svc.get_job_cost = AsyncMock(
            side_effect=ValueError("Unknown job type: 'unknown_type'")
        )
        mock_billing_svc_cls.return_value = mock_billing_svc

        response = client.get("/v1/jobs/estimate-cost?type=unknown_type")
        data = response.json()
        assert response.status_code == 400
        assert data["success"] is False
        assert data["error"]["code"] == "INVALID_JOB_TYPE"
