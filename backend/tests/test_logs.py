import asyncio
import io
import json
import logging
import re
import sys
from collections.abc import Iterator
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from celery.concurrency.base import BasePool
from celery.signals import before_task_publish, setup_logging
from celery.worker.consumer.consumer import Consumer
from fastapi.testclient import TestClient
from kombu.exceptions import DecodeError

from app import db, logs
from app.main import RequestLogMiddleware, create_app
from app.worker import celery_app as worker
from app.worker.tasks import demo_heavy
from tests.conftest import PASSWORD


@pytest.fixture
def output() -> Iterator[io.StringIO]:
    """Перехватывает строки в том виде, в каком их пишет настоящий форматтер."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(logs.JsonFormatter("api"))
    root = logging.getLogger()
    root.addHandler(handler)
    yield stream
    root.removeHandler(handler)


def lines(stream: io.StringIO) -> list[dict]:
    return [json.loads(line) for line in stream.getvalue().splitlines()]


def test_line_format() -> None:
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        record = logging.getLogger("x").makeRecord(
            "x", logging.ERROR, "f", 1, "привет %s", ("мир",), sys.exc_info(),
            extra={"user_id": 7, "data": {"args": "secret"}},
        )  # fmt: skip
    line = logs.JsonFormatter("api").format(record)
    assert "\n" not in line and "secret" not in line
    entry = json.loads(line)
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}\+00:00", entry["ts"])
    assert (entry["level"], entry["service"], entry["logger"]) == ("ERROR", "api", "x")
    assert entry["msg"] == "привет мир"
    assert entry["user_id"] == 7
    assert "RuntimeError: boom" in entry["exc"]
    assert "request_id" not in entry


def test_setup_does_not_duplicate_handlers() -> None:
    logs.setup_logging("api")
    count = len(logging.getLogger().handlers)
    logs.setup_logging("api")
    assert len(logging.getLogger().handlers) == count


def test_request_id_is_returned_and_logged(client: TestClient, output: io.StringIO) -> None:
    resp = client.get("/api/auth/me?token=hidden", headers={"X-Request-ID": "abc-123_X"})
    assert resp.headers["x-request-id"] == "abc-123_X"
    [entry] = [line for line in lines(output) if line["logger"] == "app.access"]
    assert entry["request_id"] == "abc-123_X"
    assert (entry["method"], entry["path"], entry["status"]) == ("GET", "/api/auth/me", 401)
    assert entry["duration_ms"] >= 0 and entry["client"] == "testclient"
    assert "hidden" not in json.dumps(entry)


@pytest.mark.parametrize("bad", ["a" * 65, "a b", "x;y", ""])
def test_bad_request_id_is_replaced(client: TestClient, bad: str) -> None:
    resp = client.get("/api/health/live", headers={"X-Request-ID": bad})
    assert re.fullmatch(r"[0-9a-f]{32}", resp.headers["x-request-id"])


def test_login_logs_have_no_secrets(client: TestClient, output: io.StringIO) -> None:
    def sign_in(login: str, password: str) -> None:
        client.post("/api/auth/login", json={"login": login, "password": password})

    sign_in("alice", PASSWORD)
    token = client.cookies["session"]
    sign_in("nobody", "wrong-secret")
    for _ in range(6):
        sign_in("alice", "wrong-secret")
    client.post("/api/auth/login", json={"password": "wrong-secret"})
    events = [line for line in lines(output) if line["logger"] == "app.api.auth"]
    assert {(e["msg"], e.get("reason")) for e in events} == {
        ("login ok", None),
        ("login failed", "unknown_login"),
        ("login failed", "wrong_password"),
        ("login blocked", "too_many_attempts"),
    }
    text = output.getvalue()
    assert PASSWORD not in text and "wrong-secret" not in text and token not in text


def test_request_id_reaches_task(output: io.StringIO) -> None:
    headers: dict = {}
    token = logs.request_id_var.set("req-1")
    worker.pass_request_id(headers=headers)
    logs.request_id_var.reset(token)
    assert headers == {"request_id": "req-1"}

    task = SimpleNamespace(name="demo.heavy", request=headers)
    worker.log_task_start(task_id="t1", task=task)
    assert logs.request_id_var.get() == "req-1"
    worker.log_task_end(task_id="t1", task=task, state="SUCCESS")
    assert logs.request_id_var.get() is None
    start, end = [line for line in lines(output) if line["logger"] == worker.logger.name]
    assert start["request_id"] == end["request_id"] == "req-1"
    assert (end["task"], end["task_id"], end["state"]) == ("demo.heavy", "t1", "SUCCESS")
    assert end["duration_ms"] >= 0


SECRET = "top-secret-argument"


def unknown_message() -> MagicMock:
    message = MagicMock()
    message.headers = {"id": "t-42", "task": "no.such.task", "argsrepr": f"('{SECRET}',)"}
    message.body = json.dumps([[SECRET], {}, {}]).encode()
    message.payload = [[SECRET], {}, {}]
    message.delivery_info = {}
    message.properties = {}
    message.content_type, message.content_encoding = "application/json", "utf-8"
    return message


@pytest.mark.parametrize(
    "report",
    [
        lambda c, m: Consumer.on_unknown_task(c, None, m, KeyError("no.such.task")),
        lambda c, m: Consumer.on_invalid_task(c, None, m, ValueError(SECRET)),
        lambda c, m: Consumer.on_unknown_message(c, m.payload, m),
        lambda c, m: Consumer.on_decode_error(c, m, DecodeError(SECRET)),
    ],
    ids=["unregistered", "invalid", "unknown_format", "decode_error"],
)
def test_rejected_message_body_is_not_logged(output: io.StringIO, report) -> None:
    logs.setup_logging("worker")
    message = unknown_message()
    consumer = MagicMock()
    consumer._message_report.return_value = f"body: {SECRET}"
    report(consumer, message)
    name = "celery.worker.consumer.consumer"
    [entry] = [line for line in lines(output) if line["logger"] == name]
    assert SECRET not in output.getvalue()
    if "unregistered" in entry["msg"]:
        assert (entry["task"], entry["task_id"]) == ("no.such.task", "t-42")


def test_pool_does_not_log_arguments_on_debug(
    output: io.StringIO, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(logs, "get_settings", lambda: SimpleNamespace(log_level="DEBUG"))
    logs.setup_logging("worker")
    try:
        pool = BasePool(limit=1)
        monkeypatch.setattr(pool, "on_apply", lambda *args, **kwargs: None)
        pool.apply_async(print, args=[SECRET], kwargs={"password": SECRET})
        assert SECRET not in output.getvalue()
    finally:
        monkeypatch.undo()
        logs.setup_logging("api")


def http_scope(path: str) -> dict:
    return {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "root_path": "",
        "query_string": b"",
        "headers": [(b"x-request-id", b"req-boom")],
        "client": ("testclient", 1),
        "server": ("testserver", 80),
    }


async def receive() -> dict:
    return {"type": "http.request", "body": b"", "more_body": False}


async def send(message: dict) -> None:
    return None


def request_id_after(app, path: str) -> str | None:
    """Вызов ASGI в этом же контексте: TestClient работает в другом и утечку не увидит."""

    async def call() -> str | None:
        try:
            await app(http_scope(path), receive, send)
        except RuntimeError:
            pass
        return logs.request_id_var.get()

    return asyncio.run(call())


def test_request_id_is_reset_after_request() -> None:
    async def ok(scope, receive, send) -> None:
        assert logs.request_id_var.get() == "req-boom"

    async def fail(scope, receive, send) -> None:
        raise RuntimeError("boom")

    assert request_id_after(RequestLogMiddleware(ok), "/x") is None
    assert request_id_after(RequestLogMiddleware(fail), "/x") is None


def test_unhandled_exception_is_logged_once_with_request_id(output: io.StringIO) -> None:
    app = create_app()
    raised: list[Exception] = []

    @app.get("/api/boom")
    async def boom() -> None:
        raised.append(RuntimeError("boom"))
        raise raised[0]

    assert request_id_after(app, "/api/boom") is None
    # То же, что делает uvicorn с исключением, дошедшим до него.
    logging.getLogger("uvicorn.error").error("Exception in ASGI application\n", exc_info=raised[0])
    [entry] = [line for line in lines(output) if "exc" in line]
    assert entry["request_id"] == "req-boom"
    assert "RuntimeError: boom" in entry["exc"]
    # Чужие исключения фильтр не глушит.
    logging.getLogger("uvicorn.error").error("other", exc_info=ValueError("x"))
    assert lines(output)[-1]["msg"] == "other"


def test_successful_health_check_is_not_logged(client: TestClient, output: io.StringIO) -> None:
    assert client.get("/api/health/live").status_code == 200
    assert not [line for line in lines(output) if line["logger"] == "app.access"]
    assert client.post("/api/health/live").status_code == 405
    [entry] = [line for line in lines(output) if line["logger"] == "app.access"]
    assert entry["status"] == 405


class BrokenStr:
    def __str__(self) -> str:
        raise RuntimeError("no str")


@pytest.mark.parametrize(
    ("args", "extra", "expected"),
    [
        ((), {"payload": {(1, 2): 3}}, "event"),
        ((), {"payload": BrokenStr()}, "event"),
        ((), {"payload": float("nan")}, "event"),
        ((BrokenStr(),), {}, "event %s"),
    ],
    ids=["non_string_key", "broken_str_extra", "nan", "broken_str_arg"],
)
def test_unserializable_record_is_still_one_json_line(
    args: tuple, extra: dict, expected: str
) -> None:
    record = logging.getLogger("x").makeRecord(
        "x", logging.ERROR, "f", 1, "event %s" if args else "event", args, None, extra=extra
    )
    line = logs.JsonFormatter("api").format(record)
    assert "\n" not in line
    entry = json.loads(line, parse_constant=pytest.fail)
    assert (entry["level"], entry["logger"], entry["msg"]) == ("ERROR", "x", expected)
    assert entry["ts"] and entry["serialization_error"]


def test_task_run_is_logged_through_signals(output: io.StringIO) -> None:
    result = demo_heavy.apply(args=[3])
    assert result.get()["sum_of_squares"] == 5
    events = [line for line in lines(output) if line["logger"] == worker.logger.name]
    assert [e["msg"] for e in events] == ["task started", "task finished"]
    assert {e["task_id"] for e in events} == {result.id}


def test_signals_are_connected() -> None:
    assert worker.pass_request_id in before_task_publish._live_receivers(None)
    assert worker.configure_logging in setup_logging._live_receivers(None)


@pytest.mark.parametrize("engine", [db.get_sync_engine, db.get_async_engine])
def test_sql_parameters_are_hidden(engine) -> None:
    created = engine()
    assert getattr(created, "sync_engine", created).hide_parameters is True


def test_exception_that_rejects_attributes_is_not_replaced() -> None:
    """Исключение, не принимающее новые атрибуты, доходит наружу тем же объектом."""
    import asyncio
    import dataclasses

    from app.main import RequestLogMiddleware

    @dataclasses.dataclass(frozen=True)
    class Frozen(Exception):
        pass

    original = Frozen()

    async def failing_app(scope, receive, send):  # noqa: ANN001
        raise original

    async def call() -> None:
        scope = {"type": "http", "method": "GET", "path": "/x", "headers": [], "client": None}
        await RequestLogMiddleware(failing_app)(scope, None, None)

    try:
        asyncio.run(call())
    except Frozen as caught:
        assert caught is original
    else:
        raise AssertionError("исключение должно дойти наружу")
