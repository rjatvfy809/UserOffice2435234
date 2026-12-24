# Redis с исправлениями безопасности поверх официального образа.
FROM redis:8-alpine

# Исправления пакетов Alpine (busybox и др.), которых ещё нет в базовом образе.
RUN apk upgrade --no-cache
