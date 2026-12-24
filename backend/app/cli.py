"""Команды администратора.

    python -m app.cli create-user <login>

Пароль спрашивается интерактивно: аргументом он попал бы в историю shell и список процессов.
"""

import argparse
import sys
from getpass import getpass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db import sync_session
from app.models import User
from app.security import hash_password


def create_user(login: str) -> None:
    """Создаёт пользователя. Ошибки ввода и занятый логин — ValueError с понятным текстом."""
    if not 1 <= len(login) <= 64:
        raise ValueError("Логин должен быть длиной от 1 до 64 символов")
    occupied = f"Логин «{login}» уже занят"
    with sync_session() as session:
        if session.scalar(select(User.id).where(User.login == login)) is not None:
            raise ValueError(occupied)
        password = getpass("Пароль: ")
        if not password:
            raise ValueError("Пароль не может быть пустым")
        if password != getpass("Повторите пароль: "):
            raise ValueError("Пароли не совпадают")
        session.add(User(login=login, password_hash=hash_password(password)))
        try:
            session.commit()
        except IntegrityError as error:
            # Логин заняли, пока вводился пароль.
            raise ValueError(occupied) from error


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("create-user", help="создать пользователя").add_argument("login")
    args = parser.parse_args(argv)
    try:
        create_user(args.login)
    except ValueError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    print(f"Пользователь «{args.login}» создан")
    return 0


if __name__ == "__main__":
    sys.exit(main())
