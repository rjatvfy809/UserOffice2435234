# Бэкенд: HTTP API

## Назначение

HTTP API на FastAPI. Принимает запросы фронтенда, проверяет данные схемами Pydantic, читает и
пишет Postgres, проверяет вход (сессии в Redis). Тяжёлых вычислений и очереди задач нет.

## Ключевые пути

- `backend/app/main.py` — сборка приложения, CORS, подключение роутеров под префиксом `/api`
- `backend/app/config.py` — настройки из окружения (`pydantic-settings`), единственное место чтения окружения
- `backend/app/logs.py` — формат логов (JSON), `setup_logging(service)`, `request_id_var`
- `backend/app/api/health.py` — проверки здоровья
- `backend/app/api/auth.py` — вход, выход, зависимость `current_user`
- `backend/app/sessions.py` — серверные сессии в Redis
- `backend/app/security.py` — хеширование паролей (bcrypt)
- `backend/app/api/orders.py` — чтение заявок покупателя и скачивание счёта
- `backend/app/demo_data/invoice-demo.pdf` — учебный счёт (копия `materials/invoice-demo.pdf`)
- `backend/app/orders.py` — данные заявки, названия статусов, демонстрационные состояния (без БД и FastAPI)
- `backend/app/demo_data/order.json` — учебная заявка (копия `materials/order.json`)
- `backend/app/redis.py` — `get_redis()`, общий асинхронный клиент Redis
- `backend/app/cli.py` — команда администратора `python -m app.cli create-user <login>`
  и загрузка учебных данных `python -m app.cli seed-demo [--file путь]`
- `backend/tests/` — тесты pytest
- `backend/pyproject.toml` — зависимости (uv), настройки ruff и pytest

## Публичные контракты

- `GET /api/health/live` → `{"status": "ok"}`; внешние сервисы не трогает
- `GET /api/health/ready` → `{"status": "ok" | "degraded", "db": "ok" | "fail", "redis": "ok" |
  "fail"}`; всегда 200. Причина сбоя — только в логе: `health check failed` с `dependency` и `error`
  (тип исключения, без текста)
- `POST /api/auth/login` с телом `{"login": 1..64 символа, "password": 1..72 байта UTF-8}` → 200
  `{"id", "login"}` и cookie сессии (HttpOnly, SameSite=Lax, Path=/, без Domain, Max-Age = TTL). Имя и
  `Secure` зависят от `SESSION_COOKIE_SECURE`: true — `__Host-session` с `Secure`, false — `session` без
  него (локальный HTTP). Имя задано в `Settings.session_cookie_name`, выход удаляет cookie с теми же
  атрибутами;
  401 — неверный логин, пароль или пользователь неактивен (текст один и тот же); 422 — тело не
  прошло проверку; 429 — превышен лимит попыток
- `POST /api/auth/logout` → 204, удаляет сессию и cookie; без сессии тоже 204
- `GET /api/auth/me` → `{"id", "login"}` или 401
- `GET /api/auth/config` (без входа) → `{"demo_login_enabled": bool}`
- `POST /api/auth/demo` (без тела и пароля) → сессия пользователя `demo`: те же cookie и ответ, что у
  `login` (`docs/adr/005-demo-access.md`). 404 — выключено (`DEMO_LOGIN_ENABLED`); 429 — больше
  `DEMO_LOGIN_MAX_PER_WINDOW` входов с одного IP за `LOGIN_WINDOW_SECONDS` (успех счётчик не
  сбрасывает); 503 «демо-данные не загружены» — пользователя `demo` нет или он неактивен
- `GET /api/orders` → 200, список своих заявок, новые первыми: `[{"number", "created_at",
  "currency", "processing": {"code", "title"}, "payment": {"code", "title"}, "processed_count",
  "total_count", "total_kopecks", "total_is_final"}]`
- `GET /api/orders/{number}[?state=]` → 200 `{"number", "currency", "processing": {"code", "title",
  "description", "customer_action" | null, "action_required", "steps": [{"code", "title", "state":
  "done" | "current" | "upcoming"}]}, "payment": {"code", "title"}, "payer": {"name", "inn", "kpp",
  "address", "email", "is_fictional", "note"}, "items": [{"position", "client_name",
  "supplier_name", "supplier_sku", "quantity", "unit", "unit_price_kopecks", "line_total_kopecks",
  "shipping_eta", "status", "status_title", "question"}], "processed_count", "total_count",
  "total_kopecks", "total_is_final", "invoice": {"number", "filename", "available"} | null}`.
  Чужая или несуществующая заявка — 404 с одним и тем же телом. Адреса счёта в ответе нет.
- `GET /api/orders/{number}/invoice[?state=]` → 200 PDF владельцу заявки: `Content-Type:
  application/pdf`, `Content-Disposition: attachment; filename="schet-<номер счёта>.pdf"` (в номере
  всё, кроме `A-Za-z0-9_-`, заменяется на `_`), `Cache-Control: no-store`, `X-Content-Type-Options:
  nosniff`. Файл — `INVOICE_DIR/<Order.invoice_filename>`; имя с путём и ссылка наружу каталога не
  принимаются. 404 с тем же телом, что у заявки: чужая или несуществующая заявка, счёта нет, файла
  нет, состояние без счёта (`received`, `matching`, `cancelled`). `state` — по тем же правилам, что у заявки
- `Origin`: на `POST`, `PUT`, `PATCH`, `DELETE` к `/api/*` чужой `Origin` → 403 `{"detail"}`. Свой —
  схема (`X-Forwarded-Proto`, иначе схема запроса) плюс `Host`, либо адрес из `CORS_ORIGINS`
  (порт по умолчанию не различается). Запрос без `Origin` пропускается: браузер ставит его на все
  изменяющие запросы с другого сайта, а без него приходят curl, тесты и старые клиенты, которым
  нечего подделывать чужой cookie (от старых браузеров остаётся `SameSite=Lax`). Прокси обязан
  передавать `Host` с портом (в nginx — `$http_host`). Vite подменяет `Host` на `localhost:8000`, поэтому в разработке
  работает только адрес из `CORS_ORIGINS` (`http://localhost:5173`; `127.0.0.1:5173` — 403)
- Деньги — целые копейки. Позиция без цены отдаёт `null`. `total_kopecks` — сумма оценённых
  позиций (`null`, если не оценена ни одна); `total_is_final` — все позиции оценены;
  `processed_count` — позиции в статусе `matched`
- Коды обработки: `received`, `matching`, `needs_clarification`, `offer_ready`, `preparing`,
  `shipped`, `cancelled`; оплаты: `not_invoiced`, `unpaid`, `paid`; позиции: `matched`, `pending`,
  `needs_clarification`. В `steps` ровно один шаг `current`; `needs_clarification` занимает место
  `offer_ready` (без счёта — `matching`), у отменённой заявки шаги — `received`, `cancelled`
- `state` действует только для пользователя `demo` (у остальных игнорируется): `received`,
  `matching`, `offer_ready`, `needs_clarification`, `preparing`, `shipped`, `cancelled`; другое значение — 422.
  Без параметра отдаются данные из базы. Состояния в базе ничего не меняют
- Все ответы `/api/orders*` и `/api/auth/*` при любом коде (включая 401, 403, 404, 422, 429) идут с
  `Cache-Control: no-store`
  (кроме 500 от необработанного исключения: его отправляет внешний слой Starlette)
- `seed-demo` создаёт пользователя `demo` (активен, пароль — хеш случайной строки) и заявку из
  файла; существующих пользователя и заявку не меняет. Заявка с тем же номером у другого
  пользователя — ошибка
- Ключи Redis: `session:<sha256 токена>` → id пользователя (TTL сессии),
  `login_attempts:<sha256 IP и логина>` → число попыток (TTL окна),
  `demo_login_attempts:<sha256 IP>` → число демо-входов (TTL окна)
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
- `GET /api/docs`, `GET /api/openapi.json` — документация OpenAPI; доступна только напрямую у `api`,
  через nginx — 404
- Переменные окружения: `APP_ENV`, `DATABASE_URL`, `REDIS_URL`,
  `CORS_ORIGINS` (список в формате JSON), `SESSION_TTL_SECONDS` (604800),
  `SESSION_COOKIE_SECURE` (false; за HTTPS — true), `LOGIN_MAX_ATTEMPTS` (5), `LOGIN_WINDOW_SECONDS` (900),
  `LOG_LEVEL` (INFO), `DEMO_ORDER_FILE` (`app/demo_data/order.json`),
  `INVOICE_DIR` (`app/demo_data`), `DEMO_LOGIN_ENABLED` (false; в `infra/.env.example` — true),
  `DEMO_LOGIN_MAX_PER_WINDOW` (30), `INITIAL_USERS` (пусто; JSON `{"логин": "пароль"}`, читает
  миграция `0003`, сервису `api` в Docker не передаётся; значения паролей не попадают в ошибки и `repr`)

## Инварианты

- Сессия базы подключается только как `Depends(get_session, scope="function")` и освобождается до
  отправки ответа; вход закрывает её до проверки пароля.
- Клиент Redis закрывается при остановке приложения (`lifespan` в `main.py`).
- `create-user` отклоняет логин с нулевым байтом и логин `demo`, как вход и миграция `0003`.
- `repr(Settings)` не показывает `database_url` и `redis_url`.
- Все маршруты, кроме `/api/health/*` и `/api/auth/login`, `/api/auth/demo`,
  `/api/auth/config` (а также `logout`, безвредного без сессии, и документации OpenAPI), требуют входа: новый роутер получает зависимость `current_user`.
- Пароли и токены сессий не пишутся в логи; в Redis лежит только хеш токена, в базе — хеш пароля.
- Пароль длиннее 72 байт отклоняется, а не обрезается.
- Логи пишутся только через `logging`, формат задаёт `app/logs.py`, `print` для логов не
  используется. В логи не попадают пароли, cookie, заголовок `Authorization`, тела запросов и
  ответов. Ответы с ошибкой не повторяют присланные значения.
- Попытка входа учитывается до проверки пароля; успешный вход сбрасывает счётчик. Окно
  отсчитывается от первой попытки и не продлевается.
- Все адреса начинаются с `/api`: на этот префикс настроены nginx и прокси Vite.
- Вход и выход каждого обработчика описаны моделями Pydantic, а не словарями.
- Новый роутер подключается в `create_app()` в `main.py`.
- Типы ответов дублируются вручную в `frontend/src/api.ts`. Изменил схему — измени и там.
- Тесты не требуют живых Postgres и Redis.
- Тестовый клиент работает через `httpx2`: Starlette объявила `httpx` устаревшим для `TestClient`.

## Известные ограничения

- CSRF-токена нет: защита — cookie с `SameSite=Lax` и проверка `Origin`.
- `invoice.available` означает только, что счёт выставлен и имя файла известно; наличие файла на
  диске проверяется при скачивании. Типов заявок в `frontend/src/api.ts` пока нет.
- `seed-demo` не проверяет пароль уже существующего пользователя `demo`: если его создали
  командой `create-user`, вход по паролю останется.
- Регистрации и смены пароля нет; отключить пользователя можно только правкой `is_active` в базе.
  Отдельной команды удаления всех сессий пользователя нет (неактивный не проходит `current_user`).
- Адрес клиента для лимита попыток берётся из `X-Forwarded-For`, который nginx перезаписывает;
  uvicorn доверяет заголовку от любого адреса, поэтому `api` нельзя публиковать наружу в обход nginx.
  На запущенных контейнерах проверено только, что лимит срабатывает (429); что адрес клиента
  определяется верно, не проверялось.
- Ограничения частоты запросов, кроме неудачных и демо-входов, нет. Перебор разных логинов с одного адреса
  не ограничен.

## Уточнить у человека

- Предметная область «user_office»: какие сущности и разделы API нужны.
