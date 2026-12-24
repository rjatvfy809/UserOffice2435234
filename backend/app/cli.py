"""Команды администратора.

    python -m app.cli create-user <login>
    python -m app.cli seed-demo [--file путь]

Пароль спрашивается интерактивно: аргументом он попал бы в историю shell и список процессов.
"""

import argparse
import json
import secrets
import sys
from getpass import getpass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.config import get_settings
from app.db import sync_session
from app.models import Order, OrderItem, User
from app.orders import DEMO_LOGIN, OrderData, parse_order
from app.security import hash_password


def create_user(login: str) -> None:
    """Создаёт пользователя. Ошибки ввода и занятый логин — ValueError с понятным текстом."""
    if not 1 <= len(login) <= 64:
        raise ValueError("Логин должен быть длиной от 1 до 64 символов")
    if "\x00" in login:
        raise ValueError("Логин не должен содержать нулевых байтов")
    if login == DEMO_LOGIN:
        raise ValueError("Это логин демо-покупателя, вход по паролю под ним запрещён")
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


def load_order_file(path: str) -> OrderData:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as error:
        raise ValueError(f"Не удалось прочитать файл {path}: {error.strerror}") from error
    return parse_order(raw)


def _new_order(data: OrderData, owner_id: int) -> Order:
    payer = {f"payer_{name}": value for name, value in data.payer.model_dump().items()}
    return Order(
        number=data.number,
        owner_id=owner_id,
        currency=data.currency,
        payment_status=data.payment_status,
        processing_status=data.processing_status,
        invoice_number=data.invoice.number if data.invoice else None,
        invoice_filename=data.invoice.filename if data.invoice else None,
        items=[OrderItem(**item.model_dump(exclude={"question"})) for item in data.items],
        **payer,
    )


def seed_demo(path: str) -> bool:
    """Создаёт демо-покупателя и его заявку, если их нет. True — заявка добавлена."""
    data = load_order_file(path)
    with sync_session() as session:
        try:
            user = session.scalar(select(User).where(User.login == DEMO_LOGIN))
            if user is None:
                # Пароль нигде не сохраняется: войти по паролю под демо-покупателем нельзя.
                password_hash = hash_password(secrets.token_urlsafe(32))
                user = User(login=DEMO_LOGIN, password_hash=password_hash, is_active=True)
                session.add(user)
                session.flush()
            order = session.scalar(select(Order).where(Order.number == data.number))
            if order is not None and order.owner_id != user.id:
                raise ValueError(f"Заявка {data.number} принадлежит другому пользователю")
            if order is None:
                session.add(_new_order(data, user.id))
            session.commit()
        except IntegrityError as error:
            raise ValueError("Учебные данные не записаны: конфликт в базе") from error
    return order is None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("create-user", help="создать пользователя").add_argument("login")
    seed = commands.add_parser("seed-demo", help="загрузить учебную заявку")
    seed.add_argument("--file", help="JSON заявки (по умолчанию DEMO_ORDER_FILE)")
    args = parser.parse_args(argv)
    try:
        if args.command == "create-user":
            create_user(args.login)
            message = f"Пользователь «{args.login}» создан"
        else:
            added = seed_demo(args.file or get_settings().demo_order_file)
            message = "Учебная заявка загружена" if added else "Учебная заявка уже есть"
    except ValueError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    print(message)
    return 0


if __name__ == "__main__":
    sys.exit(main())
