"""INITIAL_USERS: разбор настройки и миграция 0003 (на SQLite в памяти, Postgres не нужен)."""

import importlib.util
import traceback
from pathlib import Path
from types import ModuleType

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from pydantic import ValidationError

from app.config import Settings
from app.security import verify_password

SECRET = "s3cret-value"
VERSIONS = Path(__file__).parents[1] / "migrations" / "versions"


def load_migration(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, next(VERSIONS.glob(f"*_{name}_*.py")))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def settings(monkeypatch: pytest.MonkeyPatch, value: str) -> Settings:
    monkeypatch.setenv("INITIAL_USERS", value)
    return Settings(_env_file=None)


@pytest.mark.parametrize("value", ["", "   ", "{}"])
def test_empty_setting(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    assert settings(monkeypatch, value).initial_users == {}


def test_unset_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INITIAL_USERS", raising=False)
    assert Settings(_env_file=None).initial_users == {}


def test_setting_hides_password(monkeypatch: pytest.MonkeyPatch) -> None:
    result = settings(monkeypatch, f'{{"ivanov": "{SECRET}"}}')
    assert result.initial_users["ivanov"].get_secret_value() == SECRET
    assert SECRET not in repr(result) + str(result.model_dump())


@pytest.mark.parametrize(
    "value",
    [
        f'{{"ivanov": "{SECRET}"',
        f'"{SECRET}"',
        f'["{SECRET}"]',
        f'{{"ivanov": ["{SECRET}"]}}',
    ],
)
def test_bad_setting_does_not_leak(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    with pytest.raises(ValidationError) as error:
        settings(monkeypatch, value)
    shown = "".join(traceback.format_exception(error.value)) + repr(error.value)
    assert "initial_users" in shown
    assert SECRET not in shown


@pytest.fixture
def connection() -> sa.Connection:
    engine = sa.create_engine("sqlite://")
    with engine.connect() as connection:
        with Operations.context(MigrationContext.configure(connection)):
            load_migration("0001").upgrade()
        yield connection
    engine.dispose()


def migrate(connection: sa.Connection, monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    module = load_migration("0003")
    loaded = settings(monkeypatch, value)
    monkeypatch.setattr(module, "get_settings", lambda: loaded)
    with Operations.context(MigrationContext.configure(connection)):
        module.upgrade()


def stored(connection: sa.Connection) -> dict[str, str]:
    rows = connection.execute(sa.text("SELECT login, password_hash FROM users"))
    return {login: password_hash for login, password_hash in rows}


def test_creates_users_and_skips_existing(
    connection: sa.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    connection.execute(sa.text("INSERT INTO users (login, password_hash) VALUES ('old', 'x')"))
    migrate(connection, monkeypatch, f'{{"old": "{SECRET}", "ivanov": "{SECRET}"}}')
    users = stored(connection)
    assert users["old"] == "x"
    assert verify_password(SECRET, users["ivanov"])


def test_empty_list_creates_nobody(
    connection: sa.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    migrate(connection, monkeypatch, "")
    assert stored(connection) == {}


@pytest.mark.parametrize(
    ("login", "password"),
    [
        ("demo", SECRET),
        ("petrov", ""),
        ("petrov", SECRET + "я" * 40),
        ("", SECRET),
        ("x" * 65, SECRET),
        ("pet\\u0000rov", SECRET),
        ("petrov", SECRET + "\\ud800"),
    ],
)
def test_rejects_bad_entry(
    connection: sa.Connection, monkeypatch: pytest.MonkeyPatch, login: str, password: str
) -> None:
    value = f'{{"ivanov": "{SECRET}", "{login}": "{password}"}}'
    with pytest.raises(ValueError, match="INITIAL_USERS, логин") as error:
        migrate(connection, monkeypatch, value)
    assert SECRET not in "".join(traceback.format_exception(error.value))
    assert stored(connection) == {}


def test_offline_mode_is_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    module = load_migration("0003")
    monkeypatch.setattr(module, "get_settings", lambda: pytest.fail("настройки не нужны"))
    context = MigrationContext.configure(dialect_name="sqlite", opts={"as_sql": True})
    with Operations.context(context):
        module.upgrade()


def test_settings_repr_hides_connection_passwords(monkeypatch: pytest.MonkeyPatch) -> None:
    urls = {
        "DATABASE_URL": f"postgresql+psycopg://app:{SECRET}@db:5432/app",
        "REDIS_URL": f"redis://:{SECRET}@redis:6379/0",
    }
    for name, value in urls.items():
        monkeypatch.setenv(name, value)
    result = Settings(_env_file=None)
    assert SECRET not in repr(result) + str(result)
    # Миграции и подключения получают обычную строку.
    assert (result.database_url, result.redis_url) == tuple(urls.values())
