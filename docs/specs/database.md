# База данных: модели и миграции

## Назначение

Схема Postgres: модели SQLAlchemy 2 и миграции Alembic. Подключение даёт API асинхронные
сессии, командам `app/cli.py` — синхронные.

## Ключевые пути

- `backend/app/db.py` — `Base`, движки (ленивые), `get_session()` для API, `sync_session()` для `app/cli.py`
- `backend/app/models.py` — модели; сюда же импортировать модели из новых модулей
- `backend/migrations/env.py` — настройка Alembic, URL берётся из `app.config`
- `backend/migrations/versions/` — файлы миграций (неизменяемые после создания)
- `backend/alembic.ini` — настройки Alembic, URL базы в нём нет намеренно

## Публичные контракты

- `app.db.Base` — база всех моделей
- `app.models.User`, таблица `users`: `id` (PK), `login` (до 64 символов, уникальный индекс
  `ix_users_login`), `password_hash`, `is_active` (по умолчанию true), `created_at` (timestamptz, `now()`).
  Все поля NOT NULL
- `app.models.Order`, таблица `orders`: `id` (PK), `number` (до 32, уникальный индекс
  `ix_orders_number`), `owner_id` → `users.id` (индекс), `currency`, `payment_status`,
  `processing_status`, `payer_name`, `payer_inn`, `payer_kpp`, `payer_address`, `payer_email`,
  `payer_is_fictional`, `payer_note?`, `invoice_number?`, `invoice_filename?`, `created_at`.
  Без `?` — NOT NULL
- `app.models.OrderItem`, таблица `order_items`: `id` (PK), `order_id` → `orders.id` (ON DELETE
  CASCADE), `position`, `client_name`, `supplier_name?`, `supplier_sku?`, `quantity`, `unit`,
  `unit_price_kopecks?`, `line_total_kopecks?` (BigInteger, копейки), `shipping_eta?`, `status`.
  Уникальность (`order_id`, `position`)
- `0002` (`20261224_0002_create_orders.py`) создаёт `orders` и `order_items`, есть `downgrade`;
  написана вручную; применена на Postgres 18 24.12.2026
- Первая миграция — `0001` (`20261223_0001_create_users.py`), написана вручную; применена на Postgres 18
  при запуске стека 23.12.2026
- `0003` (`20261224_0003_create_initial_users.py`) — данные, а не схема: создаёт пользователей из
  `INITIAL_USERS` (`app.config`). Занятый логин пропускает, пароль не меняет. Неверный логин (не
  1–64 символа, `\x00`, `demo`), пустой или длиннее 72 байт пароль — ошибка без пароля в тексте;
  транзакция откатывается (на пустой базе — вместе с `0001` и `0002`), `api` не стартует. В режиме
  `--sql` ничего не пишет. `downgrade` никого не удаляет. Выполняется один раз на базу: если
  переменная была пуста или изменена позже, пользователей заводит `create-user`. Проверена
  на Postgres 18 24.12.2026 (тесты — на SQLite в памяти)
- `app.db.get_session` — зависимость FastAPI, одна `AsyncSession` на запрос. Подключается только с
  `scope="function"`: закрывается после обработчика, до отправки ответа
- `app.db.sync_session()` — синхронная сессия для `app/cli.py`
- `DATABASE_URL` вида `postgresql+psycopg://...` — один URL для обоих режимов (драйвер psycopg 3)
- В Docker миграции применяет одноразовый сервис `migrate` до старта `api`

## Инварианты

- Схему меняют только миграции. `create_all()` не вызывать.
- Существующую миграцию не править и не удалять: исправление — новая миграция поверх.
- Каждая модель должна быть импортирована в `app/models.py`, иначе автогенерация её не увидит.
- Миграцию после автогенерации читать глазами: Alembic не замечает переименований и часть изменений типов.
- Оба движка создаются с `hide_parameters=True`: параметры SQL не попадают в тексты исключений и в логи.
- Импорт `app.db` не открывает соединение: движки создаются при первом обращении.

## Известные ограничения

- Сущности — пользователь, заявка, позиция заявки; ролей нет, доступ к заявке — по владельцу.
- Допустимые значения статусов проверяет приложение, ограничений CHECK в базе нет.
- Данные лежат в `data/postgres` в корне репозитория. Postgres 18 хранит их в подпапке с номером версии;
  переход на новую основную версию требует `pg_upgrade` или выгрузки и загрузки.
- Резервного копирования нет.

## Уточнить у человека

- Следующие сущности и связи между ними.
- Нужны ли обратимые миграции (`downgrade`) или достаточно движения вперёд.
- Политика резервного копирования.
