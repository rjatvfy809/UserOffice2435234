"""Приложение Celery: очередь тяжёлых задач. Брокер и результаты — в Redis."""

import logging
import time
from contextvars import Token
from typing import Any

from celery import Celery
from celery.signals import before_task_publish, setup_logging, task_postrun, task_prerun

from app import logs
from app.config import get_settings

logger = logging.getLogger(__name__)
# task_id -> (время начала, токен contextvar). Живёт внутри одного процесса воркера.
_running: dict[str, tuple[float, Token]] = {}

settings = get_settings()

celery_app = Celery(
    "user_office",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.worker.tasks"],
)

celery_app.conf.update(
    task_default_queue="heavy",
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    result_expires=24 * 3600,
    task_track_started=True,
    # Тяжёлые задачи: подтверждать после выполнения и не брать лишнее про запас,
    # чтобы при падении воркера задача вернулась в очередь, а не потерялась.
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_time_limit=30 * 60,
    task_soft_time_limit=25 * 60,
    timezone="UTC",
)


@setup_logging.connect
def configure_logging(**kwargs: Any) -> None:
    """Пока к сигналу есть подписчик, Celery не настраивает и не перехватывает логи сам."""
    logs.setup_logging("worker")


@before_task_publish.connect
def pass_request_id(headers: dict[str, Any] | None = None, **kwargs: Any) -> None:
    request_id = logs.request_id_var.get()
    if request_id and headers is not None:
        headers["request_id"] = request_id


@task_prerun.connect
def log_task_start(task_id: str, task: Any, **kwargs: Any) -> None:
    token = logs.request_id_var.set(task.request.get("request_id"))
    _running[task_id] = (time.perf_counter(), token)
    logger.info("task started", extra={"task": task.name, "task_id": task_id})


@task_postrun.connect
def log_task_end(task_id: str, task: Any, state: str | None = None, **kwargs: Any) -> None:
    started, token = _running.pop(task_id, (None, None))
    logger.info(
        "task finished",
        extra={
            "task": task.name,
            "task_id": task_id,
            "state": state,
            "duration_ms": None
            if started is None
            else round((time.perf_counter() - started) * 1000, 1),
        },
    )
    if token is not None:
        logs.request_id_var.reset(token)
