"""Celery application configuration — separate from FastAPI."""

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "image_app",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.workers.image_tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=300,
    task_soft_time_limit=270,
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
)

celery_app.conf.task_routes = {
    "app.workers.image_tasks.text_to_image_task": {"queue": "image_generation"},
    "app.workers.image_tasks.image_to_image_task": {"queue": "image_generation"},
    "app.workers.image_tasks.multi_image_fusion_task": {"queue": "image_generation"},
    "app.workers.image_tasks.edit_image_task": {"queue": "image_generation"},
}

if __name__ == "__main__":
    celery_app.start()
