from fastapi import APIRouter, Depends
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.redis import get_redis

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
async def live() -> dict[str, str]:
    """Процесс жив. Внешние сервисы не проверяются."""
    return {"status": "ok"}


@router.get("/ready")
async def ready(
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
) -> dict[str, str]:
    """Готовность: проверяет Postgres и Redis."""
    result = {"status": "ok", "db": "ok", "redis": "ok"}
    try:
        await session.execute(text("SELECT 1"))
    except Exception:
        result["db"] = "fail"
    try:
        await redis.ping()
    except Exception:
        result["redis"] = "fail"
    if "fail" in result.values():
        result["status"] = "degraded"
    return result
