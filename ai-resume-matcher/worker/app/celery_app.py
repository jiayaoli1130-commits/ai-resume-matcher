try:
    from celery_app import celery_app
except ImportError:
    from worker.celery_app import celery_app


__all__ = ["celery_app"]
