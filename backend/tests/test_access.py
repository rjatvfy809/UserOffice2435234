import pytest
from fastapi.testclient import TestClient

from app.api import orders as orders_api
from app.config import get_settings
from app.models import User
from tests.conftest import PASSWORD, FakeRedis

ORDER_PATHS = [
    "/api" + route.path.replace("{number}", "853933") for route in orders_api.router.routes
]


def test_all_order_routes_are_covered() -> None:
    assert "/api/orders/853933/invoice" in ORDER_PATHS
    assert len(ORDER_PATHS) == 3


@pytest.mark.parametrize("path", ORDER_PATHS)
def test_order_routes_require_login(client: TestClient, path: str) -> None:
    resp = client.get(path)
    assert resp.status_code == 401
    assert resp.headers["cache-control"] == "no-store"


@pytest.fixture
def demo(user: User, monkeypatch: pytest.MonkeyPatch) -> User:
    user.login = "demo"
    monkeypatch.setattr(get_settings(), "demo_login_enabled", True)
    return user


def test_demo_login(client: TestClient, demo: User, redis: FakeRedis) -> None:
    resp = client.post("/api/auth/demo")
    assert resp.status_code == 200
    assert resp.json() == {"id": 1, "login": "demo"}
    cookie = resp.headers["set-cookie"].lower()
    for part in ("session=", "httponly", "samesite=lax", "path=/", "max-age=604800"):
        assert part in cookie
    assert client.get("/api/auth/me").json() == resp.json()
    # Повторный вход заменяет прежнюю сессию.
    assert client.post("/api/auth/demo").status_code == 200
    assert len([key for key in redis.data if key.startswith("session:")]) == 1


def test_demo_login_disabled(
    client: TestClient, demo: User, redis: FakeRedis, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "demo_login_enabled", False)
    resp = client.post("/api/auth/demo")
    assert resp.status_code == 404
    assert "set-cookie" not in resp.headers
    assert not redis.data


@pytest.mark.parametrize("case", ["missing", "inactive"])
def test_demo_login_without_user(
    client: TestClient, user: User, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    monkeypatch.setattr(get_settings(), "demo_login_enabled", True)
    if case == "inactive":
        user.login, user.is_active = "demo", False
    resp = client.post("/api/auth/demo")
    assert resp.status_code == 503
    assert resp.json() == {"detail": "демо-данные не загружены"}
    assert "set-cookie" not in resp.headers


def test_demo_login_limit(
    client: TestClient, demo: User, redis: FakeRedis, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "demo_login_max_per_window", 2)
    for _ in range(2):
        assert client.post("/api/auth/demo").status_code == 200
    assert client.post("/api/auth/demo").status_code == 429
    keys = [key for key in redis.ttl if key.startswith("demo_login_attempts:")]
    assert [redis.ttl[key] for key in keys] == [get_settings().login_window_seconds]
    other_ip = TestClient(client.app, client=("10.0.0.2", 50000))
    assert other_ip.post("/api/auth/demo").status_code == 200


@pytest.mark.parametrize("enabled", [True, False])
def test_auth_config(client: TestClient, monkeypatch: pytest.MonkeyPatch, enabled: bool) -> None:
    monkeypatch.setattr(get_settings(), "demo_login_enabled", enabled)
    resp = client.get("/api/auth/config")
    assert resp.status_code == 200
    assert resp.json() == {"demo_login_enabled": enabled}


def sign_in(client: TestClient, headers: dict):
    body = {"login": "alice", "password": PASSWORD}
    return client.post("/api/auth/login", json=body, headers=headers)


@pytest.mark.parametrize(
    "headers",
    [
        {"origin": "https://evil.example"},
        {"origin": "null"},
        {"origin": "http://testserver:8081"},
        {"origin": "https://testserver"},
        {"origin": "http://shop.example", "host": "shop.example", "x-forwarded-proto": "https"},
    ],
)
def test_foreign_origin(client: TestClient, redis: FakeRedis, headers: dict) -> None:
    resp = sign_in(client, headers)
    assert resp.status_code == 403
    assert resp.json()["detail"]
    assert "set-cookie" not in resp.headers
    assert not redis.data


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"origin": "http://testserver"},
        {"origin": "http://localhost:8080", "host": "localhost:8080"},
        {"origin": "https://shop.example", "host": "shop.example", "x-forwarded-proto": "https"},
        {
            "origin": "https://shop.example",
            "host": "shop.example:443",
            "x-forwarded-proto": "https",
        },
        {"origin": get_settings().cors_origins[0]},
    ],
)
def test_allowed_origin(client: TestClient, headers: dict) -> None:
    assert sign_in(client, headers).status_code == 200


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_every_unsafe_method_is_checked(client: TestClient, method: str) -> None:
    resp = client.request(method, "/api/orders/1", headers={"origin": "https://evil.example"})
    assert resp.status_code == 403
    assert resp.headers["cache-control"] == "no-store"


def test_get_with_foreign_origin(client: TestClient) -> None:
    resp = client.get("/api/auth/config", headers={"origin": "https://evil.example"})
    assert resp.status_code == 200


@pytest.mark.parametrize(
    ("method", "path", "body", "headers", "code"),
    [
        ("GET", "/api/auth/config", None, {}, 200),
        ("GET", "/api/auth/me", None, {}, 401),
        ("POST", "/api/auth/login", {"login": "alice", "password": PASSWORD}, {}, 200),
        ("POST", "/api/auth/login", {"login": "alice", "password": "wrong"}, {}, 401),
        ("POST", "/api/auth/login", {}, {}, 422),
        ("POST", "/api/auth/logout", None, {}, 204),
        ("POST", "/api/auth/demo", None, {"origin": "https://evil.example"}, 403),
    ],
)
def test_auth_no_store(
    client: TestClient, method: str, path: str, body: dict | None, headers: dict, code: int
) -> None:
    resp = client.request(method, path, json=body, headers=headers)
    assert resp.status_code == code
    assert resp.headers["cache-control"] == "no-store"


def test_auth_no_store_on_429(client: TestClient) -> None:
    body = {"login": "alice", "password": "wrong"}
    for _ in range(get_settings().login_max_attempts):
        client.post("/api/auth/login", json=body)
    resp = client.post("/api/auth/login", json=body)
    assert resp.status_code == 429
    assert resp.headers["cache-control"] == "no-store"
