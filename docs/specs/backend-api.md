# Бэкенд: HTTP API

## Назначение

HTTP API на FastAPI. Принимает запросы фронтенда, проверяет данные схемами Pydantic, читает и
пишет Postgres, проверяет вход (сессии в Redis), ставит тяжёлую работу в очередь Celery. Сам тяжёлых вычислений не выполняет.

## Ключевые пути

- `backend/app/main.py` — сборка приложения, CORS, подключение роутеров под префиксом `/api`
- `backend/app/config.py` — настройки из окружения (`pydantic-settings`), единственное место чтения окружения
- `backend/app/logs.py` — формат логов (JSON), `setup_logging(service)`, `request_id_var`
- `backend/app/api/health.py` — проверки здоровья
- `backend/app/api/auth.py` — вход, выход, зависимость `current_user`
- `backend/app/sessions.py` — серверные сессии в Redis
- `backend/app/security.py` — хеширование паролей (bcrypt)
- `backend/app/redis.py` — `get_redis()`, общий асинхронный клиент Redis
- `backend/app/cli.py` — команда администратора `python -m app.cli create-user <login>`
- `backend/app/api/tasks.py` — постановка задач в очередь и чтение их состояния
- `backend/tests/` — тесты pytest
- `backend/pyproject.toml` — зависимости (uv), настройки ruff и pytest

## Публичные контракты

- `GET /api/health/live` → `{"status": "ok"}`; внешние сервисы не трогает
- `GET /api/health/ready` → `{"status": "ok" | "degraded", "db": ..., "redis": ...}`; всегда 200
- `POST /api/tasks/demo` с телом `{"n": 1..50000000}` → 202 и `{"task_id", "state"}`
- `GET /api/tasks/{task_id}` → `{"task_id", "state", "result", "error"}`; `state` — состояние Celery
- `POST /api/auth/login` с телом `{"login": 1..64 символа, "password": 1..72 байта UTF-8}` → 200
  `{"id", "login"}` и cookie `session` (HttpOnly, SameSite=Lax, Path=/, Max-Age = TTL, Secure по настройке);
  401 — неверный логин, пароль или пользователь неактивен (текст один и тот же); 422 — тело не
  прошло проверку; 429 — превышен лимит попыток
- `POST /api/auth/logout` → 204, удаляет сессию и cookie; без сессии тоже 204
- `GET /api/auth/me` → `{"id", "login"}` или 401
- `/api/tasks/*` без действующей сессии → 401
- Ключи Redis: `session:<sha256 токена>` → id пользователя (TTL сессии),
  `login_attempts:<sha256 IP и логина>` → число попыток (TTL окна)
- 422 любого маршрута — `{"detail": [{"type", "loc", "msg"}]}`, без `input` и `ctx`
- Повторный вход с действующей cookie удаляет прежнюю сессию
- Заголовок `X-Request-ID`: принимается, если подходит под `^[A-Za-z0-9_-]{1,64}$`, иначе создаётся
  новый; возвращается в ответе (кроме 500 от необработанного исключения)
- Логи — строка JSON на событие: `ts` (UTC), `level`, `service`, `logger`, `msg`, `request_id`,
  поля из `extra`, `exc`. На каждый запрос одна строка `request`: `method`, `path` (без строки
  запроса), `status`, `duration_ms`, `client`; исключение — `GET /api/health/live` со статусом 200 не
  пишется (проверка здоровья раз в 10 с). Необработанное исключение — строка `unhandled exception` с
  `request_id` и `exc`; её повтор от `uvicorn.error` отфильтрован. Если запись не сериализуется
  (нестроковый ключ, ошибка в `__str__`, NaN), пишется строка с `ts`, `level`, `service`, `logger`,
  `msg`, `request_id` и `serialization_error`. Журнал доступа uvicorn выключен (`--no-access-log`).
  События входа: `login ok` (`user_id`, `login`), `login failed` и `login blocked` (`login`, `reason`)
- `GET /api/docs`, `GET /api/openapi.json` — документация OpenAPI
- Переменные окружения: `APP_ENV`, `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL`,
  `CELERY_RESULT_BACKEND`, `CORS_ORIGINS` (список в формате JSON), `SESSION_TTL_SECONDS` (604800),
  `SESSION_COOKIE_SECURE` (false; за HTTPS — true), `LOGIN_MAX_ATTEMPTS` (5), `LOGIN_WINDOW_SECONDS` (900),
  `LOG_LEVEL` (INFO)

## Инварианты

- Все маршруты, кроме `/api/health/*` и `/api/auth/login` (а также `logout`, безвредного без
  сессии, и документации OpenAPI), требуют входа: новый роутер получает зависимость `current_user`.
- Пароли и токены сессий не пишутся в логи; в Redis лежит только хеш токена, в базе — хеш пароля.
- Пароль длиннее 72 байт отклоняется, а не обрезается.
- Логи пишутся только через `logging`, формат задаёт `app/logs.py`, `print` для логов не
  используется. В логи не попадают пароли, cookie, заголовок `Authorization`, тела запросов и
  ответов, аргументы задач. Ответы с ошибкой не повторяют присланные значения.
- Попытка входа учитывается до проверки пароля; успешный вход сбрасывает счётчик. Окно
  отсчитывается от первой попытки и не продлевается.
- Все адреса начинаются с `/api`: на этот префикс настроены nginx и прокси Vite.
- Вход и выход каждого обработчика описаны моделями Pydantic, а не словарями.
- Новый роутер подключается в `create_app()` в `main.py`.
- Обработчик не ждёт результата задачи (`.get()` в API запрещён): он возвращает `task_id`.
- Типы ответов дублируются вручную в `frontend/src/api.ts`. Изменил схему — измени и там.
- Тесты не требуют живых Postgres, Redis и брокера.
- Тестовый клиент работает через `httpx2`: Starlette объявила `httpx` устаревшим для `TestClient`.

## Известные ограничения

- `GET /api/tasks/{id}` для неизвестного идентификатора возвращает `PENDING`, а не 404:
  Celery не отличает несуществующую задачу от ещё не начатой.
- CSRF-токена нет: защита только cookie с `SameSite=Lax`.
- Регистрации и смены пароля нет; отключить пользователя можно только правкой `is_active` в базе.
  Отдельной команды удаления всех сессий пользователя нет (неактивный не проходит `current_user`).
- Адрес клиента для лимита попыток берётся из `X-Forwarded-For`, который nginx перезаписывает;
  uvicorn доверяет заголовку от любого адреса, поэтому `api` нельзя публиковать наружу в обход nginx.
  На запущенных контейнерах проверено только, что лимит срабатывает (429); что адрес клиента
  определяется верно, не проверялось.
- Ограничения частоты запросов, кроме неудачных входов, нет. Перебор разных логинов с одного адреса
  не ограничен.

## Уточнить у человека

- Предметная область «user_office»: какие сущности и разделы API нужны.
- Закрывать ли `/api/docs` в боевом окружении.
