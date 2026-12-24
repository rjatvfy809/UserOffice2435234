# ADR-008: вся инфраструктура лежит в папке infra/

- Статус: принято
- Дата: 2026-12-24
- Подсистемы: infra

## Контекст

Файлы compose, Dockerfile, конфигурация nginx и скрипты были разложены по корню и `backend/`.
Человек попросил сложить всю инфраструктуру в одну папку.

## Решение

Compose-файлы, `.env.example`, Dockerfile с их `Dockerfile.dockerignore`, конфигурация nginx и скрипты
(`verify.sh`, `check-site.sh`, git-хуки) — в `infra/`. Исходный код и `data/` остаются на месте.
`.env` лежит рядом с compose-файлом: `infra/.env`. В `infra/docker-compose.yml` задано `name: user_office`,
чтобы имена проекта и контейнеров не изменились. `data/` целиком в `.gitignore`.

## Отвергнутые варианты

- Оставить compose-файлы в корне — короче команды, но инфраструктура остаётся в двух местах.

## Последствия

- Командам compose из корня нужен `-f infra/docker-compose.yml`.
- На каждом клоне: перенести `.env` в `infra/.env` и заново выполнить
  `git config core.hooksPath infra/scripts/git-hooks`, иначе аудит перед пушем не запускается.
- Контексты сборки лежат выше compose-файла; на Timeweb это не проверено (ADR-007).
- В `infra/docker-compose.prod.yml` имя проекта задать нельзя: локально он поднимается как проект `infra`,
  отдельно от основного стека.

Сборке нужен BuildKit (в Docker Compose v2 он по умолчанию): только он читает `Dockerfile.dockerignore`
и поддерживает `RUN --mount`.
