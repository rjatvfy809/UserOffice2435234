from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app import redis as redis_module
from app.api import health
from app.db import get_session
from app.main import app
from app.redis import get_redis

client = TestClient(app)

SECRET = "s3cret-value"


class Service:
    """Подмена и сессии базы, и Redis."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.closed = False

    async def execute(self, query: object) -> None:
        await self.ping()

    async def ping(self) -> None:
        if self.error:
            raise self.error

    async def aclose(self) -> None:
        self.closed = True


@pytest.fixture
def overrides() -> Iterator[dict]:
    yield app.dependency_overrides
    app.dependency_overrides.clear()


def test_live() -> None:
    resp = client.get("/api/health/live")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_ready(overrides: dict) -> None:
    overrides[get_session] = lambda: Service()
    overrides[get_redis] = lambda: Service()
    resp = client.get("/api/health/ready")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "db": "ok", "redis": "ok"}


@pytest.mark.parametrize("failed", ["db", "redis"])
def test_ready_logs_reason_without_secrets(
    overrides: dict, monkeypatch: pytest.MonkeyPatch, failed: str
) -> None:
    error = ConnectionError(f"redis://:{SECRET}@redis:6379/0")
    overrides[get_session] = lambda: Service(error if failed == "db" else None)
    overrides[get_redis] = lambda: Service(error if failed == "redis" else None)
    records: list[tuple] = []
    monkeypatch.setattr(health.logger, "warning", lambda *a, **kw: records.append((a, kw)))

    resp = client.get("/api/health/ready")

    assert resp.status_code == 200
    assert resp.json() == {"status": "degraded", "db": "ok", "redis": "ok", failed: "fail"}
    assert records == [
        (("health check failed",), {"extra": {"dependency": failed, "error": "ConnectionError"}})
    ]
    assert SECRET not in resp.text


def test_redis_client_is_closed_on_shutdown(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = Service()
    monkeypatch.setattr(redis_module.Redis, "from_url", lambda url: fake)
    redis_module._client.cache_clear()
    with TestClient(app):
        redis_module._client()
        assert not fake.closed
    assert fake.closed
    assert redis_module._client.cache_info().currsize == 0


def test_shutdown_does_not_create_redis_client(monkeypatch: pytest.MonkeyPatch) -> None:
    redis_module._client.cache_clear()
    monkeypatch.setattr(redis_module.Redis, "from_url", lambda url: pytest.fail("created"))
    with TestClient(app):
        pass
