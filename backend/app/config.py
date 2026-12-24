"""Настройки приложения. Единственное место, где читается окружение."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    # hide_input_in_errors: в окружении есть пароли, значения не должны попадать в тексты ошибок.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    app_env: str = "dev"
    # Один URL для API (async) и app/cli.py (sync): драйвер psycopg 3 умеет оба режима.
    # repr=False: в адресах есть пароли. Не SecretStr: миграции читают database_url как строку.
    database_url: str = Field("postgresql+psycopg://app:app@localhost:5432/app", repr=False)
    redis_url: str = Field("redis://localhost:6379/0", repr=False)
    cors_origins: list[str] = ["http://localhost:5173"]
    session_ttl_seconds: int = 604800
    session_cookie_secure: bool = False
    login_max_attempts: int = 5
    login_window_seconds: int = 900
    log_level: str = "INFO"
    demo_order_file: str = str(Path(__file__).parent / "demo_data" / "order.json")
    # Каталог файлов счетов: вне статики nginx, отдаются только через API с проверкой прав.
    invoice_dir: str = str(Path(__file__).parent / "demo_data")
    # Вход без пароля под демо-покупателем (docs/adr/005-demo-access.md).
    demo_login_enabled: bool = False
    demo_login_max_per_window: int = 30
    # Пользователи, которых создаёт миграция 0003: JSON «логин: пароль», пустая строка — никого.
    # NoDecode: JSON разбирает валидатор ниже.
    initial_users: Annotated[dict[str, SecretStr], NoDecode] = {}

    @property
    def session_cookie_name(self) -> str:
        # Префикс __Host- браузер принимает только с Secure и Path=/, по HTTP cookie не установится.
        return "__Host-session" if self.session_cookie_secure else "session"

    @field_validator("initial_users", mode="before")
    @classmethod
    def parse_initial_users(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        if not value.strip():
            return {}
        try:
            return json.loads(value)
        except ValueError:
            # from None: исключение разбора хранит всю исходную строку вместе с паролями.
            raise ValueError('ожидается JSON вида {"логин": "пароль"}') from None


@lru_cache
def get_settings() -> Settings:
    return Settings()
