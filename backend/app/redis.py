"""Общий асинхронный клиент Redis для API."""

from functools import lru_cache

from redis.asyncio import Redis

from app.config import get_settings


@lru_cache
def _client() -> Redis:
    return Redis.from_url(get_settings().redis_url)


async def get_redis() -> Redis:
    """Зависимость FastAPI: один клиент на процесс, создаётся при первом обращении."""
    return _client()


async def close_redis() -> None:
    """Закрывает клиент при остановке приложения, если он успел создаться."""
    if _client.cache_info().currsize:
        client = _client()
        _client.cache_clear()
        await client.aclose()
