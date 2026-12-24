from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_live() -> None:
    resp = client.get("/api/health/live")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
