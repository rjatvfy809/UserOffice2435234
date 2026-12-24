"""Вход по логину и паролю. Регистрации нет: пользователей создают app.cli и миграция 0003."""

import hashlib
import logging
import secrets
from typing import Literal, TypedDict

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, field_validator
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.config import get_settings
from app.db import get_session
from app.models import User
from app.orders import DEMO_LOGIN
from app.redis import get_redis
from app.security import hash_password, password_too_long, verify_password
from app.sessions import create_session, delete_session, get_session_user_id

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)

# Сверяется при несуществующем логине, чтобы время ответа не выдавало, есть ли такой пользователь.
DUMMY_HASH = hash_password(secrets.token_urlsafe(32))


class LoginIn(BaseModel):
    # Нулевой байт Postgres в строках не принимает.
    login: str = Field(min_length=1, max_length=64, pattern=r"^[^\x00]+$")
    password: str = Field(min_length=1)

    @field_validator("password")
    @classmethod
    def check_password_bytes(cls, value: str) -> str:
        if password_too_long(value):
            raise ValueError("Пароль длиннее 72 байт в UTF-8")
        return value


class UserOut(BaseModel):
    id: int
    login: str


class AuthConfigOut(BaseModel):
    demo_login_enabled: bool


async def find_user_by_login(session: AsyncSession, login: str) -> User | None:
    return await session.scalar(select(User).where(User.login == login))


async def find_user_by_id(session: AsyncSession, user_id: int) -> User | None:
    return await session.get(User, user_id)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail)


def _attempts_key(login: str, ip: str) -> str:
    return f"login_attempts:{hashlib.sha256(f'{ip}\n{login}'.encode()).hexdigest()}"


async def _count_attempt(redis: Redis, key: str, window_seconds: int) -> int:
    """Учитывает попытку до проверки пароля: параллельные запросы не обходят лимит."""
    async with redis.pipeline(transaction=True) as pipe:
        pipe.set(key, 0, ex=window_seconds, nx=True)
        pipe.incr(key)
        _, attempts = await pipe.execute()
    return attempts


def session_token(request: Request) -> str | None:
    """Токен из cookie сессии; её имя зависит от настройки и берётся в момент запроса."""
    return request.cookies.get(get_settings().session_cookie_name)


class CookieAttributes(TypedDict):
    key: str
    path: str
    secure: bool
    httponly: bool
    samesite: Literal["lax"]


def _cookie_attributes() -> CookieAttributes:
    """Общие для установки и удаления: без Secure и Path=/ браузер не тронет __Host- cookie."""
    return {
        "key": get_settings().session_cookie_name,
        "path": "/",
        "secure": get_settings().session_cookie_secure,
        "httponly": True,
        "samesite": "lax",
    }


async def current_user(
    token: str | None = Depends(session_token),
    redis: Redis = Depends(get_redis),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> User:
    """Зависимость для закрытых маршрутов: пользователь по cookie или 401."""
    user_id = await get_session_user_id(redis, token) if token else None
    user = await find_user_by_id(session, user_id) if user_id is not None else None
    if user is None or not user.is_active:
        raise _unauthorized("Требуется вход")
    return user


@router.post("/login")
async def login(
    body: LoginIn,
    request: Request,
    response: Response,
    old_token: str | None = Depends(session_token),
    redis: Redis = Depends(get_redis),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> UserOut:
    settings = get_settings()
    ip = request.client.host if request.client else "unknown"
    key = _attempts_key(body.login, ip)
    if (
        await _count_attempt(redis, key, settings.login_window_seconds)
        > settings.login_max_attempts
    ):
        logger.warning("login blocked", extra={"login": body.login, "reason": "too_many_attempts"})
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Слишком много попыток входа")

    user = await find_user_by_login(session, body.login)
    password_hash = user.password_hash if user else DUMMY_HASH
    active = user is not None and user.is_active
    # Соединение с базой не должно быть занято, пока считается bcrypt.
    await session.close()
    # bcrypt занимает сотни миллисекунд и не должен блокировать цикл событий.
    matches = await run_in_threadpool(verify_password, body.password, password_hash)
    if user is None or not active or not matches:
        if user is None:
            reason = "unknown_login"
        elif not matches:
            reason = "wrong_password"
        else:
            reason = "inactive"
        logger.warning("login failed", extra={"login": body.login, "reason": reason})
        raise _unauthorized("Неверный логин или пароль")

    await redis.delete(key)
    return await _start_session(response, redis, user, old_token)


async def _start_session(
    response: Response, redis: Redis, user: User, old_token: str | None
) -> UserOut:
    """Общая часть обоих способов входа: сессия, cookie и ответ."""
    settings = get_settings()
    # Повторный вход: прежняя сессия из cookie не должна остаться действующей.
    if old_token:
        await delete_session(redis, old_token)
    token = await create_session(redis, user.id, settings.session_ttl_seconds)
    response.set_cookie(value=token, max_age=settings.session_ttl_seconds, **_cookie_attributes())
    logger.info("login ok", extra={"user_id": user.id, "login": user.login})
    return UserOut(id=user.id, login=user.login)


@router.get("/config")
async def auth_config() -> AuthConfigOut:
    return AuthConfigOut(demo_login_enabled=get_settings().demo_login_enabled)


@router.post("/demo")
async def demo_login(
    request: Request,
    response: Response,
    old_token: str | None = Depends(session_token),
    redis: Redis = Depends(get_redis),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> UserOut:
    """Вход без пароля под демо-покупателем, если он включён настройкой."""
    settings = get_settings()
    if not settings.demo_login_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")
    ip = request.client.host if request.client else "unknown"
    key = f"demo_login_attempts:{hashlib.sha256(ip.encode()).hexdigest()}"
    # Счётчик не сбрасывается успехом: каждый демо-вход создаёт новую сессию в Redis.
    if (
        await _count_attempt(redis, key, settings.login_window_seconds)
        > settings.demo_login_max_per_window
    ):
        logger.warning("login blocked", extra={"login": DEMO_LOGIN, "reason": "too_many_attempts"})
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Слишком много попыток входа")
    user = await find_user_by_login(session, DEMO_LOGIN)
    if user is None or not user.is_active:
        logger.warning("login failed", extra={"login": DEMO_LOGIN, "reason": "no_demo_data"})
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "демо-данные не загружены")
    return await _start_session(response, redis, user, old_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    token: str | None = Depends(session_token),
    redis: Redis = Depends(get_redis),
) -> None:
    if token:
        await delete_session(redis, token)
    response.delete_cookie(**_cookie_attributes())


@router.get("/me")
async def me(user: User = Depends(current_user)) -> UserOut:
    return UserOut(id=user.id, login=user.login)
