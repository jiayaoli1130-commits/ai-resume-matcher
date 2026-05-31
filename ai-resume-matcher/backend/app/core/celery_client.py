from celery import Celery

from app.core.config import get_settings


def create_celery_client() -> Celery:
    settings = get_settings()
    broker_url = settings.celery_broker_url or settings.redis_url
    result_backend = settings.celery_result_backend or settings.redis_url

    celery_client = Celery(
        "ai_resume_matcher",
        broker=broker_url,
        backend=result_backend,
    )
    celery_client.conf.update(
        accept_content=["json"],
        enable_utc=True,
        result_serializer="json",
        task_serializer="json",
        timezone="UTC",
    )
    return celery_client


celery_client = create_celery_client()
