import logging

try:
    from celery_app import celery_app
except ImportError:
    from worker.celery_app import celery_app

from app.db.session import SessionLocal
from app.services.analysis_runner import run_resume_analysis
from app.services.llm import LLMError


logger = logging.getLogger(__name__)


@celery_app.task(name="worker.ping")
def ping() -> str:
    logger.info("Celery ping task received")
    return "pong"


@celery_app.task(
    bind=True,
    name="worker.run_resume_analysis_task",
    max_retries=3,
    default_retry_delay=30,
)
def run_resume_analysis_task(self, task_id: str) -> dict[str, str]:
    logger.info("Resume analysis task received: %s", task_id)
    with SessionLocal() as db:
        try:
            report = run_resume_analysis(db, task_id)
        except LLMError as exc:
            if exc.retryable:
                raise self.retry(exc=exc) from exc
            raise

        return {
            "task_id": str(report.task_id),
            "report_id": str(report.id),
            "status": "succeeded",
        }
