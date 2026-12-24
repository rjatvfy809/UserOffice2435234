import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import cli
from app.api import orders as orders_api
from app.config import get_settings
from app.models import Order, User
from app.orders import DEMO_STATES, apply_demo_state, parse_order, total_kopecks
from tests.conftest import PASSWORD

DEMO_FILE = Path(__file__).parents[1] / "app" / "demo_data" / "order.json"
RAW = json.loads(DEMO_FILE.read_text(encoding="utf-8"))
NUMBER = "853933"
TOTAL = 13_178_600


def make_order(number: str = NUMBER, owner_id: int = 1) -> Order:
    order = cli._new_order(parse_order(RAW), owner_id)
    order.number = number
    order.created_at = datetime(2026, 12, 24, tzinfo=UTC)
    return order


@pytest.fixture
def demo_client(client: TestClient, user: User, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Вошедший демо-покупатель; в «базе» его заявка и чужая."""
    user.login = "demo"
    stored = [make_order(), make_order("111", owner_id=2)]

    async def by_owner(session: object, owner_id: int) -> list[Order]:
        return [order for order in stored if order.owner_id == owner_id]

    async def by_number(session: object, number: str, owner_id: int) -> Order | None:
        found = (o for o in stored if o.number == number and o.owner_id == owner_id)
        return next(found, None)

    monkeypatch.setattr(orders_api, "find_orders_by_owner", by_owner)
    monkeypatch.setattr(orders_api, "find_order_by_number", by_number)
    resp = client.post("/api/auth/login", json={"login": "demo", "password": PASSWORD})
    assert resp.status_code == 200
    return client


def test_demo_data() -> None:
    order = parse_order(RAW)
    assert total_kopecks(order) == TOTAL == RAW["totalKopecks"]
    priced = [i for i in order.items if i.line_total_kopecks is not None]
    assert len(priced) == 9
    assert all(i.quantity * i.unit_price_kopecks == i.line_total_kopecks for i in priced)
    last = order.items[9]
    assert (last.position, last.unit_price_kopecks, last.line_total_kopecks) == (10, None, None)


def test_float_money_is_rejected() -> None:
    raw = json.loads(json.dumps(RAW))
    raw["items"][0]["unitPriceKopecks"] = 203800.0
    with pytest.raises(ValueError):
        parse_order(raw)


def test_demo_state_does_not_change_source() -> None:
    order = parse_order(RAW)
    for key in DEMO_STATES:
        apply_demo_state(order, key)
    assert order == parse_order(RAW)


@pytest.mark.parametrize(
    ("state", "processed", "total", "payment", "has_invoice"),
    [
        ("received", 0, None, "not_invoiced", False),
        ("matching", 9, TOTAL, "not_invoiced", False),
        ("offer_ready", 9, TOTAL, "unpaid", True),
        ("needs_clarification", 9, TOTAL, "unpaid", True),
        ("preparing", 9, TOTAL, "paid", True),
        ("shipped", 9, TOTAL, "paid", True),
        ("cancelled", 9, TOTAL, "not_invoiced", False),
    ],
)
def test_states(
    demo_client: TestClient,
    state: str,
    processed: int,
    total: int | None,
    payment: str,
    has_invoice: bool,
) -> None:
    body = demo_client.get(f"/api/orders/{NUMBER}", params={"state": state}).json()
    assert body["processing"]["code"] == state
    assert (body["processed_count"], body["total_count"]) == (processed, 10)
    assert body["total_kopecks"] == total
    assert body["total_is_final"] is False
    assert body["payment"]["code"] == payment
    assert (body["invoice"] is not None) == has_invoice
    current = [s for s in body["processing"]["steps"] if s["state"] == "current"]
    assert [s["code"] for s in current] == [state]
    last = body["items"][9]
    assert (last["unit_price_kopecks"], last["line_total_kopecks"]) == (None, None)
    asked = state == "needs_clarification"
    assert (last["status"] == "needs_clarification") == asked
    assert bool(last["question"]) == asked
    if asked:
        assert body["processing"]["action_required"] is True


def test_default_is_stored_data(demo_client: TestClient) -> None:
    body = demo_client.get(f"/api/orders/{NUMBER}").json()
    explicit = demo_client.get(f"/api/orders/{NUMBER}?state=offer_ready").json()
    assert body == explicit
    assert body["invoice"] == {
        "number": "DEMO-853933",
        "filename": "invoice-demo.pdf",
        "available": True,
    }
    assert body["payer"]["inn"] == RAW["payer"]["inn"]


def test_list_has_only_own_orders(demo_client: TestClient) -> None:
    body = demo_client.get("/api/orders").json()
    assert [order["number"] for order in body] == [NUMBER]
    assert body[0]["total_kopecks"] == TOTAL


def test_unknown_state(demo_client: TestClient) -> None:
    resp = demo_client.get(f"/api/orders/{NUMBER}?state=nope")
    assert resp.status_code == 422
    assert resp.json()["detail"][0]["loc"] == ["query", "state"]
    assert "nope" not in resp.text
    assert resp.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("state", ["received", "nope"])
def test_state_is_ignored_for_others(demo_client: TestClient, user: User, state: str) -> None:
    user.login = "alice"
    resp = demo_client.get(f"/api/orders/{NUMBER}?state={state}")
    assert resp.status_code == 200
    assert resp.json()["processing"]["code"] == "offer_ready"


def test_foreign_and_missing_order_look_the_same(demo_client: TestClient) -> None:
    foreign, missing, nul = (demo_client.get(f"/api/orders/{n}") for n in ("111", "222", "%00"))
    assert foreign.status_code == missing.status_code == nul.status_code == 404
    assert foreign.content == missing.content == nul.content


@pytest.mark.parametrize("path", ["/api/orders", f"/api/orders/{NUMBER}"])
def test_requires_login_and_no_store(client: TestClient, path: str) -> None:
    resp = client.get(path)
    assert resp.status_code == 401
    assert resp.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("path", ["/api/orders", f"/api/orders/{NUMBER}"])
def test_no_store(demo_client: TestClient, path: str) -> None:
    resp = demo_client.get(path)
    assert resp.status_code == 200
    assert resp.headers["cache-control"] == "no-store"


class FakeSeedSession:
    def __init__(self) -> None:
        self.rows: list = []

    def __enter__(self) -> FakeSeedSession:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def scalar(self, query) -> object:
        entity = query.column_descriptions[0]["entity"]
        return next((row for row in self.rows if isinstance(row, entity)), None)

    def add(self, row: object) -> None:
        self.rows.append(row)

    def flush(self) -> None:
        for number, row in enumerate(self.rows, 1):
            row.id = number

    def commit(self) -> None:
        self.flush()


def test_seed_demo_is_idempotent(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    session = FakeSeedSession()
    monkeypatch.setattr(cli, "sync_session", lambda: session)
    monkeypatch.setattr(get_settings(), "demo_order_file", str(DEMO_FILE))
    assert cli.main(["seed-demo"]) == 0
    assert cli.main(["seed-demo", "--file", str(DEMO_FILE)]) == 0
    user, order = session.rows
    assert (user.login, user.is_active, order.owner_id) == ("demo", True, user.id)
    assert user.password_hash.startswith("$2")
    assert (order.number, len(order.items)) == (NUMBER, 10)
    assert "уже есть" in capsys.readouterr().out


def test_seed_demo_missing_file(capsys: pytest.CaptureFixture) -> None:
    assert cli.main(["seed-demo", "--file", "/nonexistent.json"]) == 1
    assert "Не удалось прочитать" in capsys.readouterr().err


def test_order_file_without_fields_is_rejected() -> None:
    with pytest.raises(ValueError, match="Неверный формат файла заявки"):
        parse_order({})


def test_cancelled_order_has_two_steps(demo_client: TestClient) -> None:
    body = demo_client.get(f"/api/orders/{NUMBER}", params={"state": "cancelled"}).json()
    steps = [(step["code"], step["state"]) for step in body["processing"]["steps"]]
    assert steps == [("received", "done"), ("cancelled", "current")]
