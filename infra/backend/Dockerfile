# Контекст сборки — корень репозитория: Timeweb не разрешает контексты вне папки compose-файла.
# Один образ для API и миграций: команда запуска задаётся в compose-файле.
# Alpine, а не slim: в пакетах Debian оставались уязвимости HIGH без исправлений.
FROM python:3.15-alpine

# Исправления пакетов Alpine, которых ещё нет в базовом образе.
RUN apk upgrade --no-cache

COPY --from=ghcr.io/astral-sh/uv:0.13.8 /uv /uvx /bin/

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

# Системные setuptools и pip приложению не нужны (зависимости ставит uv в /opt/venv), а сканер находит
# уязвимость в setuptools, в том числе в составе pip.
RUN pip uninstall -y setuptools pip

WORKDIR /app

# Зависимости отдельным слоем: он пересобирается только при смене pyproject.toml / uv.lock.
COPY backend/pyproject.toml backend/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev

COPY backend/ ./

RUN adduser -S -D -H -u 1001 app && chown -R app /app
USER app

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
