#!/usr/bin/env bash
# Единый гейт проверки. Обязателен перед завершением любой задачи.
#
#   infra/scripts/verify.sh            всё, что доступно в окружении
#   infra/scripts/verify.sh --quick    без тестов и проверки типов
#   infra/scripts/verify.sh --hook     режим хука среды: как --quick, ошибки в stderr, код 2
#   infra/scripts/verify.sh --audit    только аудит уязвимостей зависимостей (ходит в интернет)
#   infra/scripts/verify.sh --images   собрать образы и проверить их Trivy, найти секреты в коде (ходит в интернет)
#
#   VERIFY_STRICT=1          пропущенный шаг считается провалом (для CI)
#   ALLOW_LOCKFILE_CHANGE=1  разрешить изменение лок-файлов (после согласования зависимости)
#   SKIP_AUDIT=1             пропустить аудит в --audit (только по решению человека)

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

MODE="full"
case "${1:-}" in
  "") ;;
  --quick) MODE="quick" ;;
  --hook) MODE="hook" ;;
  --audit) MODE="audit" ;;
  --images) MODE="images" ;;
  -h | --help) sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
  *) echo "Неизвестный аргумент: $1" >&2; exit 64 ;;
esac

if [ "$MODE" = "hook" ]; then
  # Среда передаёт JSON в stdin. Если хук уже останавливал агента на этом ходу —
  # не зацикливаться.
  if [ ! -t 0 ] && timeout 2 grep -q '"stop_hook_active"[[:space:]]*:[[:space:]]*true' 2>/dev/null; then
    exit 0
  fi
  exec 3>&1 1>&2
fi

PASS=0 FAIL=0 SKIP=0
FAILED=()
LOG="$(mktemp)"
trap 'rm -f "$LOG"' EXIT

run() { # run "название" команда...
  local name="$1"; shift
  if "$@" >"$LOG" 2>&1; then
    PASS=$((PASS + 1)); printf '  ok    %s\n' "$name"
  else
    FAIL=$((FAIL + 1)); FAILED+=("$name"); printf '  FAIL  %s\n' "$name"
    sed 's/^/        /' "$LOG" | tail -n 40
  fi
}

skip() { # skip "название" "причина"
  if [ "${VERIFY_STRICT:-0}" = "1" ]; then
    FAIL=$((FAIL + 1)); FAILED+=("$1 (пропуск при VERIFY_STRICT)")
    printf '  FAIL  %s — %s\n' "$1" "$2"
  else
    SKIP=$((SKIP + 1)); printf '  skip  %s — %s\n' "$1" "$2"
  fi
}

have() { command -v "$1" >/dev/null 2>&1; }
# Заглушка pyenv есть в PATH и без установленного ruff, поэтому проверяется запуск.
have_ruff() { ruff --version >/dev/null 2>&1; }
# Среда агентов в git не входит. Нет ни одного её файла — это чистый клон, проверять нечего.
has_agent_env() { [ -e AGENTS.md ] || [ -e .mcp ] || [ -e .claude ] || [ -e .mcp.json ]; }

# ---------- проверки ----------

check_shell() {
  local f rc=0
  while IFS= read -r f; do bash -n "$f" || rc=1; done \
    < <(find infra/scripts -type f \( -name '*.sh' -o -path 'infra/scripts/git-hooks/*' \))
  return $rc
}

check_json() {
  local f rc=0
  for f in docs/agents-routing.json .mcp.json .claude/settings.json frontend/package.json frontend/tsconfig.json; do
    # Файлы среды агентов в git не входят: в чистом клоне их нет.
    case $f in docs/agents-routing.json | .mcp.json | .claude/*) has_agent_env || continue ;; esac
    [ -f "$f" ] || { echo "нет файла $f"; rc=1; continue; }
    python3 -m json.tool "$f" >/dev/null || { echo "невалидный JSON: $f"; rc=1; }
  done
  return $rc
}

check_python_syntax() {
  python3 - <<'PY'
import ast, pathlib, sys
bad = 0
for root in ("backend", ".mcp"):
    for p in pathlib.Path(root).rglob("*.py"):
        if any(part in {".venv", "__pycache__"} for part in p.parts):
            continue
        try:
            ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
        except SyntaxError as e:
            print(f"{p}:{e.lineno}: {e.msg}")
            bad = 1
sys.exit(bad)
PY
}

check_protected() {
  local rc=0 out
  git rev-parse --git-dir >/dev/null 2>&1 || { echo "не git-репозиторий"; return 1; }

  out="$(git ls-files | grep -E '(^|/)\.env(\..+)?$' | grep -v '\.env\.example$' || true)"
  [ -z "$out" ] || { echo "файлы с секретами в git:"; echo "$out"; rc=1; }

  out="$(git ls-files -- data)"
  [ -z "$out" ] || { echo "данные сервисов в git:"; echo "$out"; rc=1; }

  if git rev-parse --verify -q HEAD >/dev/null; then
    # Существующие миграции неизменяемы: допустимо только добавление новых файлов.
    out="$(git diff --name-status HEAD -- backend/migrations/versions | grep -v '^A' || true)"
    [ -z "$out" ] || { echo "изменены существующие миграции (нужна новая миграция поверх):"; echo "$out"; rc=1; }

    if [ "${ALLOW_LOCKFILE_CHANGE:-0}" != "1" ]; then
      out="$(git diff --name-status HEAD -- backend/uv.lock frontend/pnpm-lock.yaml | grep -v '^A' || true)"
      [ -z "$out" ] || {
        echo "изменены лок-файлы; если зависимость согласована — ALLOW_LOCKFILE_CHANGE=1:"; echo "$out"; rc=1
      }
    fi
  fi
  return $rc
}

# Ограничения Timeweb: файл с ними отклоняется до сборки.
check_timeweb() {
  local out
  out="$(grep -nE '^[^#]*(\.\./|: *\.\. *$)|^ *(volumes|extends|include|name|privileged):' docker-compose.yml || true)"
  [ -z "$out" ] || { echo "площадка отклонит docker-compose.yml:"; echo "$out"; return 1; }
}

ruff_cmd() {
  if have_ruff; then (cd backend && ruff "$@")
  else (cd backend && uv run --frozen ruff "$@"); fi
}

audit_backend() { (cd backend && uv audit --locked --no-dev); }
audit_frontend() { (cd frontend && pnpm audit --prod); }

# Закреплён по дайджесту: сканер видит весь код и образы. Обновлять вместе с версией.
TRIVY="aquasec/trivy:0.77.0@sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36"

# Образ и код передаются файлами, а не через сокет Docker: он дал бы сканеру права root на хосте.
trivy_run() { # trivy_run каталог аргументы...
  local dir="$1"; shift
  docker run --rm -v "$dir:/scan:ro" -v user_office_trivy_cache:/root/.cache/trivy "$TRIVY" "$@"
}

scan_image() { # scan_image образ
  local dir rc=0
  dir="$(mktemp -d)"
  docker save -o "$dir/image.tar" "$1" &&
    trivy_run "$dir" image --quiet --input /scan/image.tar --scanners vuln \
      --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 || rc=1
  rm -rf "$dir"
  return $rc
}

scan_secrets() {
  local dir rc=0
  dir="$(mktemp -d)"
  git ls-files -z | tar c --null -T - | tar x -C "$dir" &&
    trivy_run "$dir" fs --quiet --scanners secret --exit-code 1 /scan || rc=1
  rm -rf "$dir"
  return $rc
}

# ---------- режим проверки образов ----------

if [ "$MODE" = "images" ]; then
  echo "Образы и секреты (Trivy)"
  compose=(docker compose -p user_office_scan --env-file /dev/null -f docker-compose.yml)
  if have docker && docker compose version >/dev/null 2>&1; then
    run "секреты в коде" scan_secrets
    run "сборка образов" "${compose[@]}" build --pull
    if [ "$FAIL" -eq 0 ]; then
      # migrate собирается из того же Dockerfile, что и api.
      for service in nginx postgres redis api; do
        run "образ $service" scan_image "user_office_scan-$service"
      done
    fi
  else
    skip "Trivy" "нет docker compose"
  fi
  echo "Итог проверки образов: ok $PASS, провалов $FAIL, пропущено $SKIP"
  [ "$FAIL" -eq 0 ] || exit 1
  exit 0
fi

# ---------- режим аудита ----------

if [ "$MODE" = "audit" ]; then
  echo "Аудит зависимостей"
  if [ "${SKIP_AUDIT:-0}" = "1" ]; then
    echo "  skip  аудит отключён через SKIP_AUDIT=1"
    exit 0
  fi
  if [ -f backend/uv.lock ]; then
    if have uv; then run "бэкенд: uv audit" audit_backend; else skip "бэкенд: uv audit" "нет uv"; fi
  else
    skip "бэкенд: uv audit" "нет backend/uv.lock (зависимости ещё не ставились)"
  fi
  if [ -f frontend/pnpm-lock.yaml ]; then
    if have pnpm; then run "фронтенд: pnpm audit" audit_frontend; else skip "фронтенд: pnpm audit" "нет pnpm"; fi
  else
    skip "фронтенд: pnpm audit" "нет frontend/pnpm-lock.yaml (зависимости ещё не ставились)"
  fi
  echo "Итог аудита: ok $PASS, провалов $FAIL, пропущено $SKIP"
  [ "$FAIL" -eq 0 ] || { echo "Найдены уязвимости или аудит не выполнен. Пуш остановлен."; exit 1; }
  exit 0
fi

# ---------- основной прогон ----------

echo "Среда и защищённые файлы"
run "синтаксис shell-скриптов" check_shell
run "валидность JSON" check_json
run "синтаксис Python" check_python_syntax
run "защищённые файлы" check_protected
if has_agent_env; then
  run "реестр и спецификации (MCP self-test)" python3 .mcp/context-server/server.py --self-test
else
  echo "  —     среда агентов в git не входит, её проверка не нужна"
fi

echo "Бэкенд"
if have_ruff || [ -d backend/.venv ]; then
  run "ruff check" ruff_cmd check -q .
  run "ruff format --check" ruff_cmd format --check -q .
else
  skip "ruff" "ruff не установлен"
fi
if [ "$MODE" = "full" ]; then
  if [ -d backend/.venv ] && have uv; then
    run "pytest, покрытие 100%" bash -c 'cd backend && uv run --frozen pytest -q --cov'
  else
    skip "pytest" "нет backend/.venv (выполнить: cd backend && uv sync)"
  fi
fi

echo "Фронтенд"
if [ "$MODE" = "full" ]; then
  if [ -d frontend/node_modules ] && have pnpm; then
    run "vue-tsc" bash -c 'cd frontend && pnpm -s typecheck'
    run "eslint" bash -c 'cd frontend && pnpm -s lint'
    run "vitest, покрытие 100%" bash -c 'cd frontend && pnpm -s test:coverage'
  else
    skip "типы, линтер, тесты" "нет frontend/node_modules (выполнить: cd frontend && pnpm install)"
  fi
else
  echo "  —     типы, линтер и тесты в быстром режиме не запускаются"
fi

echo "Инфраструктура"
if have docker && docker compose version >/dev/null 2>&1; then
  run "docker compose config (local)" docker compose --env-file infra/.env.example \
    -f infra/docker-compose.local.yml config -q
  run "docker compose config (dev)" docker compose --env-file infra/.env.example \
    -f infra/docker-compose.local.yml -f infra/docker-compose.dev.yml config -q
  run "docker compose config (Timeweb)" docker compose --env-file infra/.env.example \
    -f docker-compose.yml config -q
  run "ограничения Timeweb" check_timeweb
else
  skip "docker compose config" "нет docker compose"
fi

echo
if [ "$FAIL" -eq 0 ]; then
  echo "VERIFY PASS: ok $PASS, пропущено $SKIP"
  exit 0
fi
echo "VERIFY FAIL: ok $PASS, провалов $FAIL, пропущено $SKIP"
printf '  - %s\n' "${FAILED[@]}"
[ "$MODE" = "hook" ] && exit 2
exit 1
