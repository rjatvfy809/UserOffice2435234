import logging
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.redis import get_redis

router = APIRouter(prefix="/health", tags=["health"])
logger = logging.getLogger(__name__)

CheckResult = Literal["ok", "fail"]


class LiveOut(BaseModel):
    status: Literal["ok"]


class ReadyOut(BaseModel):
    status: Literal["ok", "degraded"]
    db: CheckResult
    redis: CheckResult


def _log_failure(dependency: str, error: Exception) -> None:
    # Только тип: в тексте исключения бывают адреса подключения и пароли.
    logger.warning(
        "health check failed",
        extra={"dependency": dependency, "error": type(error).__name__},
    )


@router.get("/live")
async def live() -> LiveOut:
    """Процесс жив. Внешние сервисы не проверяются."""
    return LiveOut(status="ok")


@router.get("/ready")
async def ready(
    session: AsyncSession = Depends(get_session, scope="function"),
    redis: Redis = Depends(get_redis),
) -> ReadyOut:
    """Готовность: проверяет Postgres и Redis."""
    db_result: CheckResult = "ok"
    redis_result: CheckResult = "ok"
    try:
        await session.execute(text("SELECT 1"))
    except Exception as error:
        db_result = "fail"
        _log_failure("db", error)
    try:
        await redis.ping()
    except Exception as error:
        redis_result = "fail"
        _log_failure("redis", error)
    status = "ok" if db_result == redis_result == "ok" else "degraded"
    return ReadyOut(status=status, db=db_result, redis=redis_result)
