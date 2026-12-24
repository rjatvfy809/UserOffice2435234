"""Настройки приложения. Единственное место, где читается окружение."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "dev"
    # Один URL для API (async) и воркера (sync): драйвер psycopg 3 умеет оба режима.
    database_url: str = "postgresql+psycopg://app:app@localhost:5432/app"
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"
    cors_origins: list[str] = ["http://localhost:5173"]
    session_ttl_seconds: int = 604800
    session_cookie_secure: bool = False
    login_max_attempts: int = 5
    login_window_seconds: int = 900
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
