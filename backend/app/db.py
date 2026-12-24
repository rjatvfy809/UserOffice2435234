"""Подключение к Postgres.

API работает через асинхронные сессии, команды app/cli.py — через синхронные.
Движки создаются лениво, чтобы импорт модуля не требовал живой базы.
"""

from collections.abc import AsyncIterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """База всех моделей. Alembic берёт схему из Base.metadata."""


@lru_cache
def get_async_engine() -> AsyncEngine:
    return create_async_engine(
        get_settings().database_url, pool_pre_ping=True, hide_parameters=True
    )


@lru_cache
def get_sync_engine() -> Engine:
    return create_engine(get_settings().database_url, pool_pre_ping=True, hide_parameters=True)


async def get_session() -> AsyncIterator[AsyncSession]:
    """Зависимость FastAPI: одна сессия на запрос.

    Подключать только как `Depends(get_session, scope="function")`: сессия закрывается до отправки
    ответа. Другой scope дал бы тому же запросу вторую сессию.
    """
    factory = async_sessionmaker(get_async_engine(), expire_on_commit=False)
    async with factory() as session:
        yield session


def sync_session() -> Session:
    """Сессия для app/cli.py: `with sync_session() as s: ...`."""
    return sessionmaker(get_sync_engine(), expire_on_commit=False)()
