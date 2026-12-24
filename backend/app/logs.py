"""Единый формат логов API и воркера: одна строка JSON на событие в stdout.

Только стандартная библиотека. Модуль не называется logging.py, чтобы не перекрыть её.
В логи не пишутся пароли, cookie, заголовок Authorization, тела запросов и ответов, аргументы
и результаты задач.
"""

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime

from app.config import get_settings

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

# Свои обработчики у этих логгеров снимаются, записи уходят в корневой.
REDIRECTED = ("uvicorn", "uvicorn.error", "celery")

# Штатные поля LogRecord. color_message добавляет uvicorn, а в data Celery кладёт
# аргументы и результат задачи, поэтому в вывод они не попадают.
_SKIPPED = frozenset(vars(logging.makeLogRecord({}))) | {
    "message",
    "asctime",
    "taskName",
    "color_message",
    "data",
}


# Начала сообщений потребителя Celery, в которые он вставляет тело и заголовки сообщения задачи.
_UNSAFE_CONSUMER_MESSAGES = (
    ("Received unregistered task", "Received unregistered task, message discarded"),
    ("Received invalid task message", "Received invalid task message, message discarded"),
    ("Received and deleted unknown message", "Received unknown message, message deleted"),
    ("Can't decode message body", "Can't decode message body"),
)


class _ConsumerBodyFilter(logging.Filter):
    """Заменяет такие сообщения текстом без тела и заголовков; имя и id задачи оставляет."""

    def filter(self, record: logging.LogRecord) -> bool:
        template = str(record.msg)
        for start, replacement in _UNSAFE_CONSUMER_MESSAGES:
            if not template.startswith(start):
                continue
            args = record.args if isinstance(record.args, tuple) else (record.args,)
            if start == "Received unregistered task" and len(args) > 2:
                error, headers = args[0], args[2]
                name = error.args[0] if isinstance(error, KeyError) and error.args else None
                task_id = headers.get("id") if isinstance(headers, dict) else None
                if name is not None:
                    record.task = str(name)[:200]
                if task_id is not None:
                    record.task_id = str(task_id)[:200]
            elif record.exc_info or args:
                # Тип ошибки без её текста: в тексте может оказаться содержимое сообщения.
                error = record.exc_info[1] if record.exc_info else args[0]
                if isinstance(error, BaseException):
                    record.error_type = type(error).__name__
            record.msg, record.args = replacement, ()
            record.exc_info, record.exc_text = None, None
            break
        return True


class _LoggedByAppFilter(logging.Filter):
    """Убирает повтор от uvicorn: эту трассировку middleware уже записал с request_id."""

    def filter(self, record: logging.LogRecord) -> bool:
        error = record.exc_info[1] if record.exc_info else None
        return not getattr(error, "logged_by_app", False)


# Один экземпляр на процесс: addFilter не добавляет тот же объект повторно.
_consumer_body_filter = _ConsumerBodyFilter()
_logged_by_app_filter = _LoggedByAppFilter()


class JsonFormatter(logging.Formatter):
    def __init__(self, service: str) -> None:
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        try:
            line = self._serialize(self._entry(record))
        except Exception as error:
            # Нестроковый ключ, ошибка в __str__, NaN: событие не теряется, а пишется кратко.
            line = self._serialize(self._fallback(record, error))
        # Одиночный суррогат не кодируется в UTF-8 и сорвал бы запись строки.
        return line.encode("utf-8", "backslashreplace").decode("utf-8")

    @staticmethod
    def _serialize(entry: dict[str, object]) -> str:
        return json.dumps(entry, ensure_ascii=False, default=str, allow_nan=False)

    def _head(self, record: logging.LogRecord) -> dict[str, object]:
        return {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "service": self.service,
            "logger": record.name,
        }

    def _fallback(self, record: logging.LogRecord, error: Exception) -> dict[str, object]:
        try:
            message = record.getMessage()
        except Exception:
            # Шаблон без аргументов.
            message = record.msg if isinstance(record.msg, str) else "<unprintable>"
        entry = self._head(record) | {"msg": message}
        request_id = request_id_var.get()
        if request_id:
            entry["request_id"] = request_id
        entry["serialization_error"] = type(error).__name__
        return entry

    def _entry(self, record: logging.LogRecord) -> dict[str, object]:
        entry = self._head(record) | {"msg": record.getMessage()}
        request_id = request_id_var.get()
        if request_id:
            entry["request_id"] = request_id
        for key, value in record.__dict__.items():
            if key not in _SKIPPED and key not in entry:
                entry[key] = value
        if record.exc_info:
            entry["exc"] = self.formatException(record.exc_info)
        return entry


class _JsonHandler(logging.StreamHandler):
    """Отдельный класс, чтобы повторный вызов setup_logging нашёл и заменил свой обработчик."""


def setup_logging(service: str) -> None:
    """Настраивает корневой логгер. Повторный вызов не дублирует обработчики."""
    root = logging.getLogger()
    for handler in [h for h in root.handlers if isinstance(h, _JsonHandler)]:
        root.removeHandler(handler)
    # __stdout__: Celery умеет подменять sys.stdout логгером, что дало бы рекурсию.
    handler = _JsonHandler(sys.__stdout__)
    handler.setFormatter(JsonFormatter(service))
    root.addHandler(handler)
    root.setLevel(get_settings().log_level.upper())

    for name in REDIRECTED:
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.setLevel(logging.NOTSET)
        logger.propagate = True
    # На уровне INFO эти логгеры Celery печатают аргументы и результат задачи.
    for name in ("celery.app.trace", "celery.worker.strategy"):
        logging.getLogger(name).setLevel(max(root.level, logging.WARNING))
    # На уровне DEBUG пул печатает аргументы задачи.
    logging.getLogger("celery.pool").setLevel(max(root.level, logging.INFO))
    logging.getLogger("celery.worker.consumer.consumer").addFilter(_consumer_body_filter)
    logging.getLogger("uvicorn.error").addFilter(_logged_by_app_filter)
