"""Настоящие запросы и seed-demo на SQLite в памяти; схема — из миграций Alembic."""

import asyncio
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import cli
from app.api import auth
from app.api import orders as orders_api
from app.models import Order, User
from tests.test_orders import DEMO_FILE, NUMBER, make_order

MIGRATIONS = Path(__file__).parents[1] / "migrations"


class AsyncWrapper:
    """Асинхронные `scalar` и `scalars` поверх синхронной сессии: этого хватает запросам."""

    def __init__(self, session: Session) -> None:
        self.session = session

    async def scalar(self, query):
        return self.session.scalar(query)

    async def scalars(self, query):
        return self.session.scalars(query)

    async def get(self, model, key):
        return self.session.get(model, key)


@pytest.fixture
def engine() -> Iterator[Engine]:
    engine = create_engine("sqlite://", poolclass=StaticPool)
    revisions = reversed(list(ScriptDirectory(str(MIGRATIONS)).walk_revisions()))
    with engine.begin() as connection:
        with Operations.context(MigrationContext.configure(connection)):
            for revision in revisions:
                revision.module.upgrade()
    yield engine
    engine.dispose()


def add_user(engine: Engine, login: str) -> int:
    with Session(engine) as session:
        user = User(login=login, password_hash="x")
        session.add(user)
        session.commit()
        return user.id


def test_queries(engine: Engine) -> None:
    alice, bob = add_user(engine, "alice"), add_user(engine, "bob")
    with Session(engine) as session:
        older, newer = make_order("1", alice), make_order("2", alice)
        newer.created_at = newer.created_at.replace(day=25)
        session.add_all([older, newer, make_order("3", bob)])
        session.commit()

    def run(query, *arguments):
        # Сессия закрыта до проверок: не загруженные позиции дали бы DetachedInstanceError.
        with Session(engine) as session:
            return asyncio.run(query(AsyncWrapper(session), *arguments))

    by_alice = run(orders_api.find_orders_by_owner, alice)
    assert [order.number for order in by_alice] == ["2", "1"]
    assert [order.number for order in run(orders_api.find_orders_by_owner, bob)] == ["3"]
    for order in by_alice:
        assert [item.position for item in order.items] == list(range(1, 11))
    found = run(orders_api.find_order_by_number, "3", bob)
    assert (found.owner_id, len(found.items)) == (bob, 10)
    assert run(orders_api.find_order_by_number, "3", alice) is None
    assert run(orders_api.find_order_by_number, "4", bob) is None


def test_find_user(engine: Engine) -> None:
    alice = add_user(engine, "alice")
    with Session(engine) as session:
        db = AsyncWrapper(session)
        assert asyncio.run(auth.find_user_by_login(db, "alice")).id == alice
        assert asyncio.run(auth.find_user_by_login(db, "bob")) is None
        assert asyncio.run(auth.find_user_by_id(db, alice)).login == "alice"
        assert asyncio.run(auth.find_user_by_id(db, alice + 1)) is None


def snapshot(engine: Engine) -> tuple:
    with Session(engine) as session:
        users = [(u.id, u.login, u.password_hash) for u in session.scalars(select(User))]
        orders = [
            (o.id, o.number, o.owner_id, [item.id for item in o.items])
            for o in session.scalars(select(Order))
        ]
    return users, orders


def test_seed_demo(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "sync_session", lambda: Session(engine, expire_on_commit=False))
    assert cli.seed_demo(str(DEMO_FILE)) is True
    first = snapshot(engine)
    users, orders = first
    assert [login for _, login, _ in users] == ["demo"]
    assert [(number, len(items)) for _, number, _, items in orders] == [(NUMBER, 10)]
    assert cli.seed_demo(str(DEMO_FILE)) is False
    assert snapshot(engine) == first


def test_seed_demo_foreign_order(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    bob = add_user(engine, "bob")
    with Session(engine) as session:
        session.add(make_order(NUMBER, bob))
        session.commit()
    before = snapshot(engine)
    monkeypatch.setattr(cli, "sync_session", lambda: Session(engine, expire_on_commit=False))
    with pytest.raises(ValueError, match="другому пользователю"):
        cli.seed_demo(str(DEMO_FILE))
    assert snapshot(engine) == before
