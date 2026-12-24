"""Настройки приложения. Единственное место, где читается окружение."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "dev"
    # Один URL для API (async) и app/cli.py (sync): драйвер psycopg 3 умеет оба режима.
    database_url: str = "postgresql+psycopg://app:app@localhost:5432/app"
    redis_url: str = "redis://localhost:6379/0"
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


@lru_cache
def get_settings() -> Settings:
    return Settings()
