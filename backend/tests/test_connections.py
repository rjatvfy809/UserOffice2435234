"""Сессии базы и клиент Redis создаются без подключения: живые сервисы не нужны."""

import asyncio

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session, sync_session
from app.redis import close_redis, get_redis


def test_request_gets_async_session() -> None:
    async def collect() -> list[AsyncSession]:
        return [session async for session in get_session()]

    [session] = asyncio.run(collect())
    assert isinstance(session, AsyncSession)
    assert session.sync_session.expire_on_commit is False


def test_cli_gets_sync_session() -> None:
    with sync_session() as session:
        assert session.expire_on_commit is False


def test_redis_client_is_shared() -> None:
    async def get_twice() -> tuple[Redis, Redis]:
        try:
            return await get_redis(), await get_redis()
        finally:
            await close_redis()

    first, second = asyncio.run(get_twice())
    assert first is second
