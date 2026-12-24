"""Серверные сессии в Redis.

Клиент получает случайный токен, в Redis хранится только его SHA-256: по содержимому
Redis нельзя восстановить cookie.
"""

import hashlib
import secrets

from redis.asyncio import Redis


def _key(token: str) -> str:
    return f"session:{hashlib.sha256(token.encode()).hexdigest()}"


async def create_session(redis: Redis, user_id: int, ttl_seconds: int) -> str:
    token = secrets.token_urlsafe(32)
    await redis.set(_key(token), user_id, ex=ttl_seconds)
    return token


async def get_session_user_id(redis: Redis, token: str) -> int | None:
    value = await redis.get(_key(token))
    return None if value is None else int(value)


async def delete_session(redis: Redis, token: str) -> None:
    await redis.delete(_key(token))
