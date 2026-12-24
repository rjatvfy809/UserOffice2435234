# Инфраструктура: Docker, nginx, окружение

## Назначение

Запуск всего приложения в Docker Compose: Postgres, Redis, миграции, API и nginx.
nginx отдаёт собранный фронтенд и проксирует `/api/` на бэкенд. Dozzle показывает логи всех
контейнеров проекта в одном месте. Отдельный состав — для выкладки на Timeweb
(`docs/adr/007-timeweb-deploy.md`).

## Ключевые пути

- `docker-compose.yml` — основной состав сервисов
- `docker-compose.dev.yml` — надстройка для разработки: порты на localhost, перезапуск API при правке
- `docker-compose.prod.yml` — самостоятельный состав для Timeweb Cloud App Platform (не надстройка)
- `backend/Dockerfile` — один образ для `api` и `migrate`
- `postgres/Dockerfile`, `redis/Dockerfile` — официальные образы плюс `apk upgrade`; в Postgres утилита `gosu` заменена на `su-exec` (лежит в `/usr/bin/gosu`)
- `nginx/Dockerfile` — сборка фронтенда и образ nginx; контекст сборки — корень репозитория
- `nginx/default.conf` — прокси `/api/`, кеш `/assets/`, запасной маршрут на `index.html`
- `nginx/security-headers.conf` — защитные заголовки (CSP, `nosniff`, `DENY` и другие), в образе
  `/etc/nginx/snippets/`
- `.env.example` — образец окружения; `.env` в git не попадает
- `data/postgres`, `data/redis` — данные сервисов на хосте
- `data/dozzle/users.yml` — пользователи страницы логов (только хеши паролей)

## Публичные контракты

- Наружу опубликованы только nginx на `HTTP_PORT` и страница логов на `LOGS_BIND_ADDR:LOGS_PORT`
- Сервисы: `postgres`, `redis`, `migrate` (одноразовый), `api` (порт 8000 внутри сети), `nginx`,
  `dozzle`
- Порядок запуска: `postgres` здоров → `migrate` завершился успешно → `api` → `api` здоров → `nginx`
- Проверки здоровья есть у всех постоянных сервисов: `postgres` (`pg_isready`), `redis` (`redis-cli ping`),
  `api` (`GET /api/health/live`), `nginx` (`GET /healthz`),
  `dozzle` (`/dozzle healthcheck`)
- Надстройка для разработки открывает `DEV_API_PORT`, `DEV_POSTGRES_PORT`, `DEV_REDIS_PORT` только на 127.0.0.1
- Полный список переменных — `.env.example`; настройки входа (`SESSION_TTL_SECONDS`,
  `SESSION_COOKIE_SECURE`, `LOGIN_MAX_ATTEMPTS`, `LOGIN_WINDOW_SECONDS`) обязательны и в существующем `.env`
- В существующий `.env` нужно дописать и переменные логов: `LOG_LEVEL`, `LOG_MAX_SIZE`, `LOG_MAX_FILES`,
  `LOGS_BIND_ADDR`, `LOGS_PORT`, а также `DEMO_ORDER_FILE`, `INVOICE_DIR`,
  `DEMO_LOGIN_ENABLED`, `DEMO_LOGIN_MAX_PER_WINDOW` (значения-образцы — в `.env.example`)
- Все ответы nginx несут заголовки из `security-headers.conf` (`always`, и на ошибках), версия
  nginx скрыта (`server_tokens off`). HSTS нет. `/api/docs`, `/api/redoc` и `/api/openapi.json`
  через nginx отвечают 404 (Swagger грузит скрипты с CDN и раскрывает схему API); открывать напрямую
  у `api` (надстройка разработки)
- `api` запускается с `--no-server-header` (в `docker-compose.yml`; в надстройке разработки — нет)
- Пользователь создаётся командой `docker compose exec api python -m app.cli create-user <login>`
- Начальных пользователей один раз на базу создаёт миграция `0003` из `INITIAL_USERS`
  (`docs/specs/database.md`); в `.env` JSON берётся в одинарные кавычки

### Логи

- Все сервисы пишут в stdout/stderr, логи хранит Docker (`json-file`). Ротация — якорь `x-logging`:
  `LOG_MAX_SIZE` на файл, `LOG_MAX_FILES` файлов на контейнер. Dozzle ничего не хранит, истории
  дольше ротации нет; после пересоздания контейнера его старые логи пропадают.
- `api` пишет строки JSON (`backend/app/logs.py`, уровень — `LOG_LEVEL`); nginx пишет
  журнал доступа в JSON (`log_format json_log`), `/healthz` не журналируется. `request_id` назначает
  nginx и передаёт в `api` заголовком `X-Request-ID`.
- Страница логов: `http://<LOGS_BIND_ADDR>:<LOGS_PORT>`, вход по логину и паролю
  (`DOZZLE_AUTH_PROVIDER=simple`), аналитика выключена, видны только контейнеры этого проекта
  (метка `com.docker.compose.project`). `LOGS_BIND_ADDR` — `127.0.0.1` или адрес хоста в приватной
  сети или VPN. Этот адрес должен существовать на хосте в момент запуска контейнера.
- Пользователя Dozzle создают до первого запуска (пароль спрашивается и не попадает в историю shell):

  ```bash
  mkdir -p data/dozzle
  read -rsp 'Пароль Dozzle: ' P && echo &&
    docker compose run --rm --no-deps -T dozzle generate <login> --password "$P" > data/dozzle/users.yml
  unset P
  ```

  Пока команда выполняется, пароль виден в списке процессов хоста.
- Если `./data` или `./data/dozzle` уже создал Docker (от root), `mkdir` или запись `users.yml` дадут
  `Permission denied`. Тогда перед командой выше сменить владельца только этой папки (остальное в
  `./data` не трогать):

  ```bash
  sudo mkdir -p data/dozzle
  sudo chown -R "$(id -u):$(id -g)" data/dozzle
  ```

  Если стек уже запущен, после создания `users.yml` перезапустить Dozzle: `docker compose restart dozzle`.
- **Риск.** Доступ к сокету Docker, даже примонтированному `:ro`, равен возможности читать логи и
  метаданные всех контейнеров хоста (фильтр проекта — настройка интерфейса, а не защита), а при
  взломе Dozzle — управлять Docker, то есть всем хостом. Страницу нельзя открывать в интернет;
  соединение идёт по HTTP.

## Выкладка на Timeweb

Состав `docker-compose.prod.yml`: `nginx` (первым — на него площадка направляет домен; хост-порт
`APP_PORT`, по умолчанию 8080), `postgres`, `redis`, `migrate` (миграции и `seed-demo`), `api`.
Томов и Dozzle нет; каждый деплой начинается с пустых данных и сбрасывает сессии. HTTPS завершает
прокси площадки. `SESSION_COOKIE_SECURE` по умолчанию `true`; `CORS_ORIGINS` строится из
`PUBLIC_ORIGIN`, иначе проверка `Origin` отклонит вход. Ограничения и риски — в ADR-007.

Шаги в панели:

1. Создать приложение из репозитория, выбрать ветку (автодеплой по коммиту в неё включён по
   умолчанию).
2. Фреймворк — Docker Compose.
3. «Расширенные настройки → Путь до директории проекта»: `/docker-compose.prod.yml`.
4. Задать переменные `POSTGRES_PASSWORD` (случайный, только латинские буквы и цифры) и
   `PUBLIC_ORIGIN` (внешний адрес без слэша в конце, например `https://example.com`).
   Необязательная `INITIAL_USERS` — `{"ivanov":"пароль"}` (в панели без внешних кавычек). База
   пустая при каждом деплое, поэтому пользователи создаются каждый раз заново; смена пароля —
   правка переменной и новый деплой. Заведённые после деплоя через `create-user` пропадут.
5. После деплоя открыть `<PUBLIC_ORIGIN>/?demo=1`: должна сразу показаться заявка.

Деплой на площадке ещё не выполнялся, эти шаги составлены по её документации.

## Инварианты

- `add_header` в `location` отменяет заголовки уровня `server`: в таком `location` нужен свой
  `include` файла заголовков.
- В compose нет значений: только `${VAR:?...}`. Отсутствие переменной останавливает запуск с ошибкой.
  Исключение — `docker-compose.prod.yml`: несекретные значения заданы прямо (ADR-007).
  Второе намеренное отступление — `INITIAL_USERS: ${INITIAL_USERS:-}` в обоих файлах: переменная
  необязательна, без неё запуск не останавливается. Её получает только `migrate`.
- Новая переменная добавляется одновременно в `.env.example`, compose и `backend/app/config.py`.
  Переменные, которые читает только compose, в `config.py` не добавляются.
- Postgres и Redis наружу не публикуются ни в основном, ни в prod-файле.
- Новый сервис получает `logging: *logging`.
- Dockerfile ставят зависимости строго по лок-файлам (`uv sync --frozen`, `pnpm install --frozen-lockfile`).
- Redis работает с `noeviction`: вытеснение ключей разлогинило бы пользователей и сбросило счётчики
  попыток входа.
- Данные сервисов — только в `./data`, именованных томов нет; в prod-файле томов нет совсем.
- Контейнер бэкенда работает не от root (пользователь `app`, uid 1001).
- Новый постоянный сервис добавляется сразу с `healthcheck`.
- nginx перезаписывает `X-Forwarded-For` адресом клиента, а `api` доверяет заголовку от любого адреса
  (`--forwarded-allow-ips=*`). Это безопасно, только пока `api` не опубликован наружу в обход nginx.
- Адрес бэкенда в nginx — `api:8000`: переименование сервиса требует правки `nginx/default.conf`.

## Известные ограничения

- Сканирование базовых образов Trivy 23.12.2026 (уровни HIGH и CRITICAL): `python:3.15-slim` — 54,
  из них 53 без исправления в Debian; `node:24-alpine` — 26 (только этап сборки); `postgres:18-alpine` —
  33, включая CRITICAL в Go-библиотеке утилиты `gosu`; `redis:8-alpine` — 9 в busybox;
  `nginx:1.29-alpine` — 78, включая CRITICAL в brotli. После этого nginx переведён на поддерживаемую ветку `1.30-alpine` (ветка 1.29 больше не обновляется), и для него исправления ставит `apk upgrade`
  при сборке; для `postgres` и `redis` — свои Dockerfile с `apk upgrade`, в Postgres `gosu` заменена на
  `su-exec` (старый файл удалён, замена лежит в `/usr/bin/gosu`). Повторное сканирование собранных
  образов `postgres`, `redis` и `nginx` в тот же день: HIGH и CRITICAL — 0 во всех трёх. Образ бэкенда:
  53 HIGH в пакетах Debian без исправлений; сканер также называет `setuptools`, хотя в итоговом
  образе его файлов нет (удалён при сборке, остался в нижнем слое).
- Образы `postgres`, `redis`, `nginx` собираются; Postgres запускался отдельно и принимал подключения.
  Весь стек поднимался 23.12.2026 на значениях `.env.example`, все проверки здоровья прошли. Теги `python:3.15-slim`, `node:24-alpine`, `postgres:18-alpine`,
  `redis:8-alpine`, `nginx:1.30-alpine` не закреплены по дайджесту.
- Папки `./data/*` создаёт Docker от root; владельцем содержимого становятся пользователи контейнеров.
- Свой HTTPS не настроен: nginx слушает только порт 80; без внешнего прокси пароль и cookie идут
  открытым текстом. За HTTPS нужно
  `SESSION_COOKIE_SECURE=true`. nginx передаёт бэкенду `Host $http_host` (с портом) и
  `X-Forwarded-Proto $scheme`: по ним бэкенд узнаёт свой `Origin`. За внешним прокси с HTTPS nginx
  должен передавать исходную схему (только от доверенного прокси) либо внешний `https`-адрес должен
  быть в `CORS_ORIGINS`, иначе все изменяющие запросы, включая вход, получат 403. Там же нужны
  `set_real_ip_from <адрес прокси>` и `real_ip_header`, иначе все клиенты получат один адрес и
  ограничение попыток входа превратится в блокировку логина для всех.
  На Timeweb адреса прокси неизвестны, `real_ip` не настроен (ADR-007).
- Проверка `api` смотрит только живость процесса; недоступность Postgres или Redis видна в
  `/api/health/ready`, но контейнер нездоровым не делает.
- Ограничений по памяти и процессору у сервисов нет.
- CI не настроен.
- `migrate`, команда `app.cli`, `error_log` nginx, Postgres и Redis пишут
  обычный текст, не JSON. Строки `error_log` nginx содержат адрес запроса вместе с параметрами.
- Сервис `dozzle` (`v11.6.5`) запускался: здоров, без входа отвечает 401. Вход в его страницу
  и фильтр по проекту глазами не проверялись.

## Уточнить у человека

- Нужен ли CI и на какой площадке.
- Ограничения ресурсов для сервисов.
