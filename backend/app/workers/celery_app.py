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
    task_time_limit=360,
    task_soft_time_limit=330,
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    beat_schedule={
        "expire-due-subscriptions-hourly": {
            "task": "app.workers.image_tasks.expire_due_subscriptions_task",
            "schedule": 3600.0,
        },
        "reconcile-stale-jobs-every-10-minutes": {
            "task": "app.workers.image_tasks.reconcile_stale_jobs_task",
            "schedule": 600.0,
        },
    },
)

celery_app.conf.task_routes = {
    "app.workers.image_tasks.text_to_image_task": {"queue": "image_generation"},
    "app.workers.image_tasks.image_to_image_task": {"queue": "image_generation"},
    "app.workers.image_tasks.edit_image_task": {"queue": "image_generation"},
    "app.workers.image_tasks.expire_due_subscriptions_task": {"queue": "celery"},
    "app.workers.image_tasks.reconcile_stale_jobs_task": {"queue": "celery"},
}

if __name__ == "__main__":
    celery_app.start()
