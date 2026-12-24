import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.worker.tasks import demo_heavy
from tests.conftest import PASSWORD

client = TestClient(app)


@pytest.fixture
def authed(client: TestClient) -> TestClient:
    resp = client.post("/api/auth/login", json={"login": "alice", "password": PASSWORD})
    assert resp.status_code == 200
    return client


def test_live() -> None:
    resp = client.get("/api/health/live")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_demo_heavy_runs_without_broker() -> None:
    # apply() выполняет задачу в текущем процессе, брокер не нужен.
    assert demo_heavy.apply(args=(4,)).get() == {"n": 4, "sum_of_squares": 14}


def test_demo_rejects_out_of_range(authed: TestClient) -> None:
    resp = authed.post("/api/tasks/demo", json={"n": 0})
    assert resp.status_code == 422
