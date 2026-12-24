"""Отказы команд администратора: каждая ошибка — понятный текст и код 1, без трассировки."""

import runpy
import sys

import pytest
from sqlalchemy.exc import IntegrityError

from app import cli
from tests.test_orders import DEMO_FILE


class ConflictSession:
    """Пустая база, в которой запись не проходит: логин или заявку успел занять другой процесс."""

    def __enter__(self) -> ConflictSession:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def scalar(self, query: object) -> None:
        return None

    def add(self, item: object) -> None:
        return None

    def flush(self) -> None:
        return None

    def commit(self) -> None:
        raise IntegrityError("INSERT", {}, Exception("duplicate key"))


def answer(monkeypatch: pytest.MonkeyPatch, *passwords: str) -> None:
    answers = iter(passwords)
    monkeypatch.setattr(cli, "getpass", lambda prompt: next(answers))
    monkeypatch.setattr(cli, "sync_session", ConflictSession)


@pytest.mark.parametrize(
    ("login", "passwords", "message"),
    [
        ("", (), "от 1 до 64"),
        ("a" * 65, (), "от 1 до 64"),
        ("alice", ("",), "не может быть пустым"),
        ("alice", ("one", "two"), "не совпадают"),
        ("alice", ("one", "one"), "уже занят"),
    ],
)
def test_create_user_errors(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
    login: str,
    passwords: tuple[str, ...],
    message: str,
) -> None:
    answer(monkeypatch, *passwords)
    assert cli.main(["create-user", login]) == 1
    assert message in capsys.readouterr().err


def test_seed_demo_conflict(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    monkeypatch.setattr(cli, "sync_session", ConflictSession)
    assert cli.main(["seed-demo", "--file", str(DEMO_FILE)]) == 1
    assert "конфликт в базе" in capsys.readouterr().err


@pytest.mark.filterwarnings("ignore:.*found in sys.modules:RuntimeWarning")
def test_run_as_module(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["app.cli", "seed-demo", "--file", "/nonexistent.json"])
    with pytest.raises(SystemExit) as exit_info:
        runpy.run_module("app.cli", run_name="__main__")
    assert exit_info.value.code == 1
