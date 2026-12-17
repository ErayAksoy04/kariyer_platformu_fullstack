"""Redis broker kullanan Celery asenkron görev kuyruğu yapılandırması."""

from app.config import settings

try:
    from celery import Celery

    celery_app = Celery(
        "kariyer_platformu",
        broker=settings.celery_broker_url,
        backend=settings.celery_result_backend,
        include=["app.workers.tasks"],
    )
    celery_app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="Europe/Istanbul",
        task_acks_late=True,
        worker_prefetch_multiplier=1,
    )
except ImportError:
    celery_app = None
