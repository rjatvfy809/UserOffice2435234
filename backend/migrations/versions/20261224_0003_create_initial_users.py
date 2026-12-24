"""Начальные пользователи из INITIAL_USERS.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.config import get_settings
from app.orders import DEMO_LOGIN
from app.security import MAX_PASSWORD_BYTES, hash_password, password_too_long

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

users = sa.table("users", sa.column("login", sa.String), sa.column("password_hash", sa.String))


def _problem(login: str, password: str) -> str | None:
    if not 1 <= len(login) <= 64 or "\x00" in login:
        return "логин должен быть длиной от 1 до 64 символов без нулевых байтов"
    if login == DEMO_LOGIN:
        return "это логин демо-покупателя, вход по паролю под ним запрещён"
    if not password:
        return "пароль не может быть пустым"
    try:
        if password_too_long(password):
            return f"пароль длиннее {MAX_PASSWORD_BYTES} байт в UTF-8"
        login.encode()
    except UnicodeError:
        return "логин или пароль содержит недопустимые символы"
    return None


def upgrade() -> None:
    # В режиме --sql базы нет, а хеши паролей не должны попадать в текст SQL.
    if op.get_context().as_sql:
        return
    initial = {
        login: password.get_secret_value()
        for login, password in get_settings().initial_users.items()
    }
    for login, password in initial.items():
        if problem := _problem(login, password):
            raise ValueError(f"INITIAL_USERS, логин {login!r}: {problem}")

    bind = op.get_bind()
    for login, password in initial.items():
        if bind.scalar(sa.select(users.c.login).where(users.c.login == login)) is None:
            bind.execute(
                users.insert().values(login=login, password_hash=hash_password(password))
            )


def downgrade() -> None:
    # Пользователей не удаляем: у них могут быть заявки, и не отличить их от заведённых вручную.
    pass
