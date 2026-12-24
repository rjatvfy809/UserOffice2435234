"""Постановка тяжёлых задач в очередь и чтение их состояния.

API только ставит задачу и читает результат. Сама работа идёт в воркере.
"""

from typing import Any

from celery.result import AsyncResult
from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from app.api.auth import current_user
from app.worker.celery_app import celery_app
from app.worker.tasks import demo_heavy

router = APIRouter(prefix="/tasks", tags=["tasks"], dependencies=[Depends(current_user)])


class DemoTaskIn(BaseModel):
    n: int = Field(default=1_000_000, ge=1, le=50_000_000)


class TaskOut(BaseModel):
    task_id: str
    state: str
    result: Any | None = None
    error: str | None = None


@router.post("/demo", status_code=status.HTTP_202_ACCEPTED)
async def enqueue_demo(body: DemoTaskIn) -> TaskOut:
    task = demo_heavy.delay(body.n)
    return TaskOut(task_id=task.id, state=task.state)


@router.get("/{task_id}")
async def get_task(task_id: str) -> TaskOut:
    res = AsyncResult(task_id, app=celery_app)
    out = TaskOut(task_id=task_id, state=res.state)
    if res.successful():
        out.result = res.result
    elif res.failed():
        out.error = str(res.result)
    return out
