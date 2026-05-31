import logging
import os

from celery import Celery


def _configure_logging() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


_configure_logging()
logger = logging.getLogger(__name__)

broker_url = os.getenv("CELERY_BROKER_URL", os.getenv("REDIS_URL", "redis://redis:6379/0"))
result_backend = os.getenv(
    "CELERY_RESULT_BACKEND", os.getenv("REDIS_URL", "redis://redis:6379/1")
)
task_module = f"{__package__}.tasks" if __package__ else "tasks"

celery_app = Celery(
    "ai_resume_matcher",
    broker=broker_url,
    backend=result_backend,
    include=[task_module],
)

celery_app.conf.update(
    accept_content=["json"],
    enable_utc=True,
    result_serializer="json",
    task_serializer="json",
    task_track_started=True,
    timezone="UTC",
    worker_hijack_root_logger=False,
)
celery_app.autodiscover_tasks([task_module], related_name=None)

logger.info("Celery app configured")
