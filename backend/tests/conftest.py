"""Подмены Redis и базы: тестам не нужны живые сервисы."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.api import auth
from app.db import get_session
from app.main import app
from app.models import User
from app.redis import get_redis
from app.security import hash_password

PASSWORD = "correct horse"


class FakeRedis:
    """Только те команды, которыми пользуется код входа. TTL запоминается, но не истекает."""

    def __init__(self) -> None:
        self.data: dict[str, bytes] = {}
        self.ttl: dict[str, int] = {}

    async def get(self, key: str) -> bytes | None:
        return self.data.get(key)

    async def set(self, key: str, value: object, ex: int | None = None, nx: bool = False) -> bool:
        return self._set(key, value, ex, nx)

    async def delete(self, key: str) -> None:
        self.data.pop(key, None)
        self.ttl.pop(key, None)

    def pipeline(self, transaction: bool = True) -> FakePipeline:
        return FakePipeline(self)

    def _set(self, key: str, value: object, ex: int | None, nx: bool) -> bool:
        if nx and key in self.data:
            return False
        self.data[key] = str(value).encode()
        if ex is not None:
            self.ttl[key] = ex
        return True

    def _incr(self, key: str) -> int:
        value = int(self.data.get(key, b"0")) + 1
        self.data[key] = str(value).encode()
        return value


class FakePipeline:
    def __init__(self, redis: FakeRedis) -> None:
        self.redis = redis
        self.commands: list = []

    async def __aenter__(self) -> FakePipeline:
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None

    def set(self, key: str, value: object, ex: int | None = None, nx: bool = False) -> None:
        self.commands.append(lambda: self.redis._set(key, value, ex, nx))

    def incr(self, key: str) -> None:
        self.commands.append(lambda: self.redis._incr(key))

    async def execute(self) -> list:
        return [command() for command in self.commands]


class FakeSession:
    """Вход закрывает сессию до проверки пароля; запросы к базе подменяют функции find_*."""

    async def close(self) -> None:
        return None


@pytest.fixture
def redis() -> FakeRedis:
    return FakeRedis()


@pytest.fixture
def user() -> User:
    return User(id=1, login="alice", password_hash=hash_password(PASSWORD), is_active=True)


@pytest.fixture
def client(redis: FakeRedis, user: User, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    async def by_login(session: object, login: str) -> User | None:
        return user if login == user.login else None

    async def by_id(session: object, user_id: int) -> User | None:
        return user if user_id == user.id else None

    monkeypatch.setattr(auth, "find_user_by_login", by_login)
    monkeypatch.setattr(auth, "find_user_by_id", by_id)
    app.dependency_overrides[get_redis] = lambda: redis
    app.dependency_overrides[get_session] = FakeSession
    yield TestClient(app)
    app.dependency_overrides.clear()
