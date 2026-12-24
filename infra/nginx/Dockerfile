# Контекст сборки — корень репозитория (см. infra/docker-compose.local.yml).
FROM node:24-alpine AS build
WORKDIR /src
RUN npm install -g pnpm@12.30.1
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN --mount=type=cache,target=/root/.local/share/pnpm/store pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm build

FROM nginx:1.30-alpine AS web
# Исправления пакетов Alpine, которых ещё нет в базовом образе.
RUN apk upgrade --no-cache
COPY infra/nginx/default.conf /etc/nginx/conf.d/default.conf
COPY infra/nginx/security-headers.conf /etc/nginx/snippets/security-headers.conf
COPY --from=build /src/dist /usr/share/nginx/html

# Для Timeweb: настоящий адрес посетителя, HSTS и перенаправление с APP_PORT на HTTPS.
FROM web AS timeweb
COPY infra/nginx/timeweb-*.conf /etc/nginx/snippets/

# Последней стоит обычная сборка: её берёт локальный стек.
FROM web
