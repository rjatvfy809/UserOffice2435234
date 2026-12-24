import asyncio
import hashlib
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.types import Message, Receive, Scope, Send

from app.api import orders as orders_api
from app.config import get_settings
from app.db import get_session
from app.main import app
from app.models import Order, User
from tests.conftest import PASSWORD, FakeSession
from tests.test_orders import NUMBER, make_order

PDF = Path(__file__).parents[1] / "app" / "demo_data" / "invoice-demo.pdf"
URL = f"/api/orders/{NUMBER}/invoice"


@pytest.fixture
def stored(client: TestClient, user: User, monkeypatch: pytest.MonkeyPatch) -> dict[str, Order]:
    """Демо-покупатель вошёл; в «базе» его заявка и чужая."""
    user.login = "demo"
    orders = {NUMBER: make_order(), "111": make_order("111", owner_id=2)}

    async def by_number(session: object, number: str, owner_id: int) -> Order | None:
        order = orders.get(number)
        return order if order and order.owner_id == owner_id else None

    monkeypatch.setattr(orders_api, "find_order_by_number", by_number)
    resp = client.post("/api/auth/login", json={"login": "demo", "password": PASSWORD})
    assert resp.status_code == 200
    return orders


def not_found_body(client: TestClient) -> bytes:
    return client.get("/api/orders/222").content


@pytest.mark.parametrize("state", ["", "?state=offer_ready", "?state=shipped"])
def test_download(client: TestClient, stored: dict, state: str) -> None:
    resp = client.get(URL + state)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.headers["content-disposition"] == 'attachment; filename="schet-DEMO-853933.pdf"'
    assert resp.headers["cache-control"] == "no-store"
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert len(resp.content) == int(resp.headers["content-length"]) == PDF.stat().st_size
    assert hashlib.sha256(resp.content).digest() == hashlib.sha256(PDF.read_bytes()).digest()


def test_download_name_is_sanitized(client: TestClient, stored: dict) -> None:
    stored[NUMBER].invoice_number = 'a"/..\r\nсчёт'
    disposition = client.get(URL).headers["content-disposition"]
    prefix, suffix = 'attachment; filename="schet-a', '.pdf"'
    assert disposition.startswith(prefix) and disposition.endswith(suffix)
    assert set(disposition[len(prefix) : -len(suffix)]) == {"_"}


@pytest.mark.parametrize("path", ["/api/orders/111/invoice", "/api/orders/222/invoice"])
def test_foreign_and_missing_order(client: TestClient, stored: dict, path: str) -> None:
    resp = client.get(path)
    assert resp.status_code == 404
    assert resp.content == not_found_body(client)
    assert resp.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("state", ["received", "matching"])
def test_state_without_invoice(client: TestClient, stored: dict, state: str) -> None:
    resp = client.get(f"{URL}?state={state}")
    assert resp.status_code == 404
    assert resp.content == not_found_body(client)


def test_unknown_state(client: TestClient, stored: dict) -> None:
    assert client.get(f"{URL}?state=nope").status_code == 422


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("invoice_number", None),
        ("invoice_filename", None),
        ("invoice_filename", "no-such-file.pdf"),
        ("invoice_filename", "../../etc/passwd"),
        ("invoice_filename", "/etc/passwd"),
        ("invoice_filename", "../demo_data/invoice-demo.pdf"),
        ("invoice_filename", ".."),
        ("invoice_filename", "a\x00.pdf"),
    ],
)
def test_no_file(client: TestClient, stored: dict, field: str, value: str | None) -> None:
    setattr(stored[NUMBER], field, value)
    resp = client.get(URL)
    assert resp.status_code == 404
    assert resp.content == not_found_body(client)


def test_symlink_out_of_directory(
    client: TestClient, stored: dict, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = tmp_path / "invoices"
    directory.mkdir()
    (tmp_path / "secret.pdf").write_bytes(b"secret")
    (directory / "invoice-demo.pdf").symlink_to(tmp_path / "secret.pdf")
    monkeypatch.setattr(get_settings(), "invoice_dir", str(directory))
    assert client.get(URL).status_code == 404


def test_invoice_path_rejects_non_pdf(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """В каталоге счетов лежит и order.json: под видом PDF он отдаваться не должен."""
    (tmp_path / "order.json").write_text("{}")
    (tmp_path / "ok.PDF").write_bytes(b"%PDF-1.4")
    monkeypatch.setattr(get_settings(), "invoice_dir", str(tmp_path))
    assert orders_api._invoice_path("order.json") is None
    assert orders_api._invoice_path("ok.PDF") == (tmp_path / "ok.PDF").resolve()


def test_session_is_closed_before_file_is_sent(client: TestClient, stored: dict) -> None:
    events: list[str] = []

    async def tracked_session() -> AsyncIterator[FakeSession]:
        events.append("opened")
        yield FakeSession()
        events.append("closed")

    async def tracked_app(scope: Scope, receive: Receive, send: Send) -> None:
        async def tracked_send(message: Message) -> None:
            events.append(message["type"])
            await send(message)

        await app(scope, receive, tracked_send)

    app.dependency_overrides[get_session] = tracked_session
    browser = TestClient(tracked_app, cookies=client.cookies)
    assert browser.get(URL).status_code == 200
    # Одна сессия на запрос, и она закрыта до первого байта ответа.
    assert events[:3] == ["opened", "closed", "http.response.start"]
    assert events.count("opened") == 1


def test_path_is_resolved_outside_event_loop(
    client: TestClient, stored: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = orders_api._invoice_path
    in_loop: list[bool] = []

    def spy(filename: str) -> Path | None:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            in_loop.append(False)
        else:
            in_loop.append(True)
        return original(filename)

    monkeypatch.setattr(orders_api, "_invoice_path", spy)
    assert client.get(URL).status_code == 200
    assert in_loop == [False]
