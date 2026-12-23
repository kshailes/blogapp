from celery import Celery
from celery.schedules import crontab

from app.config import get_settings

celery_app = Celery(
    "blogapp",
    broker=get_settings().CELERY_BROKER_URL,
    include=["app.tasks"],
)
celery_app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_ignore_result=True,
    broker_connection_retry_on_startup=True,
    timezone="UTC",
    beat_schedule={
        "delete-unverified-users": {
            "task": "app.tasks.delete_unverified_users",
            "schedule": crontab(hour=3, minute=0),  # every day at 03:00 UTC
        },
    },
)
