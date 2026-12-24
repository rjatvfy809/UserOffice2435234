import contextlib
import logging
import re
import time
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api import auth, health, orders
from app.config import get_settings
from app.logs import request_id_var, setup_logging
from app.redis import close_redis

NO_STORE_PREFIXES = ("/api/orders/", "/api/auth/")
REQUEST_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")

HEALTH_PATH = "/api/health/live"
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
DEFAULT_PORTS = {"http": ":80", "https": ":443"}

logger = logging.getLogger(__name__)
access_logger = logging.getLogger("app.access")


class RequestLogMiddleware:
    """Назначает запросу X-Request-ID и пишет одну строку доступа (без строки запроса)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = Headers(scope=scope).get("x-request-id", "")
        request_id = incoming if REQUEST_ID.fullmatch(incoming) else uuid.uuid4().hex
        # Если обработчик упадёт, ответ 500 отправит уже внешний слой Starlette.
        status_code = 500

        async def send_with_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        token = request_id_var.set(request_id)
        started = time.perf_counter()
        try:
            await self.app(scope, receive, send_with_id)
        except Exception as error:
            # Пока request_id не сброшен. Метка убирает повтор этой трассировки от uvicorn.
            logger.exception("unhandled exception")
            # Исключение может не принимать новые атрибуты (например, замороженный dataclass):
            # тогда останется повтор от uvicorn, но исходная ошибка не подменится.
            with contextlib.suppress(Exception):
                error.logged_by_app = True
            raise
        finally:
            # Проверка здоровья идёт раз в 10 с: успешную не пишем.
            if scope["path"] != HEALTH_PATH or status_code != 200:
                client = scope.get("client")
                access_logger.info(
                    "request",
                    extra={
                        "method": scope["method"],
                        "path": scope["path"],
                        "status": status_code,
                        "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                        "client": client[0] if client else None,
                    },
                )
            request_id_var.reset(token)


class NoStoreMiddleware:
    """`Cache-Control: no-store` на все ответы о заявках и о входе, включая 401, 403, 422 и 429.

    На 500 от необработанного исключения не действует: его отправляет внешний слой Starlette.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "")
        if scope["type"] != "http" or not (path + "/").startswith(NO_STORE_PREFIXES):
            await self.app(scope, receive, send)
            return

        async def send_no_store(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)["Cache-Control"] = "no-store"
            await send(message)

        await self.app(scope, receive, send_no_store)


def _origin(value: str) -> str:
    """Origin в сравнимом виде: нижний регистр, без порта по умолчанию."""
    value = value.strip().lower()
    scheme = value.partition("://")[0]
    return value.removesuffix(DEFAULT_PORTS.get(scheme, ""))


class OriginCheckMiddleware:
    """403 на изменяющий запрос к /api/* с чужим `Origin`.

    Свой адрес — схема (X-Forwarded-Proto или схема запроса) и Host. Запрос без Origin
    пропускается: его присылают не браузеры.
    """

    def __init__(self, app: ASGIApp, allowed: list[str]) -> None:
        self.app = app
        self.allowed = {_origin(item) for item in allowed}

    def _is_foreign(self, scope: Scope) -> bool:
        headers = Headers(scope=scope)
        origin = headers.get("origin")
        if origin is None:
            return False
        proto = headers.get("x-forwarded-proto", "").split(",")[0].strip() or scope["scheme"]
        own = _origin(f"{proto}://{headers.get('host', '')}")
        return _origin(origin) != own and _origin(origin) not in self.allowed

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] == "http"
            and scope["method"] in UNSAFE_METHODS
            and scope["path"].startswith("/api/")
            and self._is_foreign(scope)
        ):
            response = JSONResponse({"detail": "Запрос с чужого адреса отклонён"}, status_code=403)
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)


def _printable(value: object) -> object:
    """Заменяет одиночные суррогаты: JSON их принимает, а в UTF-8 ответа они не кодируются."""
    if isinstance(value, str):
        return value.encode("utf-8", "replace").decode("utf-8")
    return value


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """422 без `input` и `ctx`: в них возвращалось бы присланное клиентом, включая пароль."""
    errors = [
        {
            "type": error["type"],
            "loc": [_printable(part) for part in error["loc"]],
            "msg": _printable(error["msg"]),
        }
        for error in exc.errors()
    ]
    return JSONResponse({"detail": errors}, status_code=422)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    await close_redis()


def create_app() -> FastAPI:
    setup_logging("api")
    settings = get_settings()
    app = FastAPI(
        title="user_office API",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    # Самый внутренний слой: отказ получает те же заголовки и строку в логе, что и прочие ответы.
    app.add_middleware(OriginCheckMiddleware, allowed=settings.cors_origins)
    app.add_middleware(NoStoreMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    # Добавлен последним, поэтому стоит снаружи и видит все ответы, включая CORS.
    app.add_middleware(RequestLogMiddleware)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    api = APIRouter(prefix="/api")
    api.include_router(health.router)
    api.include_router(auth.router)
    api.include_router(orders.router)
    app.include_router(api)
    return app


app = create_app()
