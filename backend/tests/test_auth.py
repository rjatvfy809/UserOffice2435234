import pytest
from fastapi.testclient import TestClient

from app import cli
from app.api import auth
from app.config import get_settings
from app.db import get_session
from app.models import User
from app.security import hash_password, verify_password
from tests.conftest import PASSWORD, FakeRedis


def sign_in(client: TestClient, login: str = "alice", password: str = PASSWORD):
    return client.post("/api/auth/login", json={"login": login, "password": password})


def test_hash_and_verify() -> None:
    hashed = hash_password("секрет")
    assert hashed != "секрет"
    assert verify_password("секрет", hashed)
    assert not verify_password("другой", hashed)


def test_long_password_is_rejected() -> None:
    with pytest.raises(ValueError):
        hash_password("я" * 37)  # 74 байта
    assert not verify_password("a" * 73, hash_password("a" * 72))


def test_login_sets_cookie_and_me_works(client: TestClient, redis: FakeRedis) -> None:
    resp = sign_in(client)
    assert resp.status_code == 200
    assert resp.json() == {"id": 1, "login": "alice"}
    cookie = resp.headers["set-cookie"].lower()
    for part in ("session=", "httponly", "samesite=lax", "path=/", "max-age=604800"):
        assert part in cookie
    assert "secure" not in cookie
    token = resp.cookies["session"]
    assert not any(token in key for key in redis.data)
    assert client.get("/api/auth/me").json() == {"id": 1, "login": "alice"}


@pytest.mark.parametrize(("login", "password"), [("alice", "wrong"), ("nobody", PASSWORD)])
def test_bad_credentials(client: TestClient, login: str, password: str) -> None:
    resp = sign_in(client, login, password)
    assert resp.status_code == 401
    assert resp.json() == {"detail": "Неверный логин или пароль"}
    assert "set-cookie" not in resp.headers


def test_inactive_user(client: TestClient, user: User) -> None:
    assert sign_in(client).status_code == 200
    user.is_active = False
    assert client.get("/api/auth/me").status_code == 401
    assert sign_in(client).json() == {"detail": "Неверный логин или пароль"}


def test_password_over_72_bytes(client: TestClient) -> None:
    assert sign_in(client, password="я" * 37).status_code == 422


def test_lockout_after_limit(client: TestClient, redis: FakeRedis) -> None:
    for _ in range(get_settings().login_max_attempts):
        assert sign_in(client, password="wrong").status_code == 401
    assert sign_in(client).status_code == 429
    assert list(redis.ttl.values()) == [get_settings().login_window_seconds]


def test_success_resets_counter(client: TestClient) -> None:
    limit = get_settings().login_max_attempts
    for _ in range(2):
        for _ in range(limit - 1):
            assert sign_in(client, password="wrong").status_code == 401
        assert sign_in(client).status_code == 200


def test_logout_drops_session(client: TestClient, redis: FakeRedis) -> None:
    token = sign_in(client).cookies["session"]
    resp = client.post("/api/auth/logout")
    assert resp.status_code == 204
    assert "max-age=0" in resp.headers["set-cookie"].lower()
    assert not any(key.startswith("session:") for key in redis.data)
    # Старый токен не действует, даже если клиент прислал его снова.
    client.cookies.set("session", token)
    assert client.get("/api/auth/me").status_code == 401


def test_logout_without_session(client: TestClient) -> None:
    assert client.post("/api/auth/logout").status_code == 204


def test_protected_route_requires_login(client: TestClient) -> None:
    assert client.get("/api/auth/me").status_code == 401


class FakeDbSession:
    def __init__(self, existing: int | None = None) -> None:
        self.existing = existing
        self.added: list[User] = []

    def __enter__(self) -> FakeDbSession:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def scalar(self, query: object) -> int | None:
        return self.existing

    def add(self, user: User) -> None:
        self.added.append(user)

    def commit(self) -> None:
        return None


def test_cli_creates_user(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    session = FakeDbSession()
    monkeypatch.setattr(cli, "sync_session", lambda: session)
    monkeypatch.setattr(cli, "getpass", lambda prompt: PASSWORD)
    assert cli.main(["create-user", "bob"]) == 0
    assert verify_password(PASSWORD, session.added[0].password_hash)
    assert PASSWORD not in capsys.readouterr().out


def test_cli_rejects_taken_login(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    monkeypatch.setattr(cli, "sync_session", lambda: FakeDbSession(existing=1))
    assert cli.main(["create-user", "bob"]) == 1
    assert "занят" in capsys.readouterr().err


@pytest.mark.parametrize(
    "body",
    [
        {"login": "alice", "password": "s3cret-value" * 10},
        {"password": "s3cret-value"},
        {"login": 5, "password": "s3cret-value"},
    ],
)
def test_422_does_not_echo_input(client: TestClient, body: dict) -> None:
    resp = client.post("/api/auth/login", json=body)
    assert resp.status_code == 422
    assert "s3cret-value" not in resp.text
    assert all(set(error) == {"type", "loc", "msg"} for error in resp.json()["detail"])


@pytest.mark.parametrize(
    "body",
    [
        r'{"login": "alice", "password": "\ud800"}',
        r'{"login": "\ud800", "password": "x"}',
        r'{"login": "\ud800"}',
    ],
)
def test_lone_surrogate_is_422(client: TestClient, body: str) -> None:
    resp = client.post(
        "/api/auth/login", content=body, headers={"content-type": "application/json"}
    )
    assert resp.status_code == 422


def test_relogin_drops_previous_session(client: TestClient, redis: FakeRedis) -> None:
    first = sign_in(client).cookies["session"]
    assert sign_in(client, password="wrong").status_code == 401
    assert client.get("/api/auth/me").status_code == 200
    second = sign_in(client).cookies["session"]
    assert first != second
    assert len([key for key in redis.data if key.startswith("session:")]) == 1
    client.cookies.clear()
    client.cookies.set("session", first)
    assert client.get("/api/auth/me").status_code == 401


def test_session_ttl_matches_setting(client: TestClient, redis: FakeRedis) -> None:
    assert sign_in(client).status_code == 200
    ttl = [redis.ttl[key] for key in redis.data if key.startswith("session:")]
    assert ttl == [get_settings().session_ttl_seconds]


def test_secure_cookie(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "session_cookie_secure", True)
    assert "secure" in sign_in(client).headers["set-cookie"].lower()


@pytest.mark.parametrize(("secure", "name"), [(False, "session"), (True, "__Host-session")])
@pytest.mark.parametrize("way", ["login", "demo"])
def test_cookie_modes(
    client: TestClient,
    user: User,
    redis: FakeRedis,
    monkeypatch: pytest.MonkeyPatch,
    secure: bool,
    name: str,
    way: str,
) -> None:
    monkeypatch.setattr(get_settings(), "session_cookie_secure", secure)
    monkeypatch.setattr(get_settings(), "demo_login_enabled", True)
    # Secure-cookie клиент возвращает только по HTTPS.
    browser = TestClient(client.app, base_url=f"{'https' if secure else 'http'}://testserver")

    def enter():
        if way == "demo":
            user.login = "demo"
            return browser.post("/api/auth/demo")
        return sign_in(browser)

    def attributes(resp) -> set[str]:
        parts = resp.headers["set-cookie"].split("; ")
        assert parts[0].startswith(f"{name}=")
        return {part.lower() for part in parts[1:]}

    expected = {"path=/", "httponly", "samesite=lax"} | ({"secure"} if secure else set())
    resp = enter()
    assert resp.status_code == 200
    assert attributes(resp) >= expected | {"max-age=604800"}
    assert not any(part.startswith("domain") for part in attributes(resp))
    token = resp.cookies[name]
    assert browser.get("/api/auth/me").status_code == 200

    # Повторный вход читает cookie под тем же именем и удаляет прежнюю сессию.
    assert enter().cookies[name] != token
    assert len([key for key in redis.data if key.startswith("session:")]) == 1

    resp = browser.post("/api/auth/logout")
    assert resp.status_code == 204
    assert attributes(resp) >= expected | {"max-age=0"}
    assert ("secure" in attributes(resp)) is secure
    assert name not in browser.cookies
    assert not any(key.startswith("session:") for key in redis.data)


def test_secure_mode_ignores_unprefixed_cookie(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = sign_in(client).cookies["session"]
    monkeypatch.setattr(get_settings(), "session_cookie_secure", True)
    client.cookies.clear()
    client.cookies.set("session", token)
    assert client.get("/api/auth/me").status_code == 401


def test_counters_are_per_login_and_ip(client: TestClient) -> None:
    for _ in range(get_settings().login_max_attempts):
        assert sign_in(client, password="wrong").status_code == 401
    assert sign_in(client).status_code == 429
    assert sign_in(client, login="bob").status_code == 401
    other_ip = TestClient(client.app, client=("10.0.0.2", 50000))
    assert sign_in(other_ip).status_code == 200


def test_unknown_login_still_checks_bcrypt(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    checked: list[str] = []

    def fake_verify(password: str, password_hash: str) -> bool:
        checked.append(password_hash)
        return False

    monkeypatch.setattr(auth, "verify_password", fake_verify)
    assert sign_in(client, login="nobody").status_code == 401
    assert checked == [auth.DUMMY_HASH]


def test_session_is_closed_before_password_check(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    events: list[str] = []

    class TrackedSession:
        async def close(self) -> None:
            events.append("closed")

    def fake_verify(password: str, password_hash: str) -> bool:
        events.append("verified")
        return True

    client.app.dependency_overrides[get_session] = TrackedSession
    monkeypatch.setattr(auth, "verify_password", fake_verify)
    assert sign_in(client).status_code == 200
    assert events == ["closed", "verified"]


@pytest.mark.parametrize(("login", "message"), [("a\x00b", "нулевых байтов"), ("demo", "демо")])
def test_cli_rejects_forbidden_login(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    login: str,
    message: str,
) -> None:
    session = FakeDbSession()
    monkeypatch.setattr(cli, "sync_session", lambda: session)
    monkeypatch.setattr(cli, "getpass", lambda prompt: PASSWORD)
    assert cli.main(["create-user", login]) == 1
    assert message in capsys.readouterr().err
    assert not session.added


def test_broken_json_is_422_with_position(client: TestClient) -> None:
    response = client.post(
        "/api/auth/login", content="{", headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", 1]
