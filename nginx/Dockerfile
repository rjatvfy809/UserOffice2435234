# Контекст сборки — корень репозитория (см. docker-compose.yml).
FROM node:24-alpine AS build
WORKDIR /src
RUN npm install -g pnpm@12
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN --mount=type=cache,target=/root/.local/share/pnpm/store pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm build

FROM nginx:1.30-alpine
# Исправления пакетов Alpine, которых ещё нет в базовом образе.
RUN apk upgrade --no-cache
COPY nginx/default.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/dist /usr/share/nginx/html
