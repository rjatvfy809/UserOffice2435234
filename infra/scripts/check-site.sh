#!/usr/bin/env bash
# Проверка работающего сайта (после деплоя или локального стека). Данных не меняет: одна
# демо-сессия, которая тут же завершается. Cookie не печатаются.
#
#   infra/scripts/check-site.sh <адрес>              например https://example.com или http://localhost:8080
#   infra/scripts/check-site.sh <адрес> --demo-off   демо-вход выключен: проверки со входом пропускаются

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
NUMBER=853933
MISSING=000000
INVOICE="$ROOT/backend/app/demo_data/invoice-demo.pdf"
HEADERS_CONF="$ROOT/infra/nginx/security-headers.conf"
FOREIGN_ORIGIN="https://foreign.example"

usage() { sed -n '2,6p' "$0" | sed 's/^# \{0,1\}//'; }

BASE="" DEMO_OFF=0
for arg in "$@"; do
  case "$arg" in
    --demo-off) DEMO_OFF=1 ;;
    -h | --help) usage; exit 0 ;;
    http://* | https://*) BASE="${arg%/}" ;;
    *) echo "Неизвестный аргумент: $arg" >&2; exit 64 ;;
  esac
done
[ -n "$BASE" ] || { usage >&2; exit 64; }
if [[ ! "$BASE" =~ ^https?://[^/@?#]+$ ]]; then
  echo "Адрес — только схема, хост и порт: https://example.com" >&2
  exit 64
fi

SCHEME="${BASE%%://*}"
HOSTPORT="${BASE#*://}"
if [[ "$HOSTPORT" == \[* ]]; then HOST="${HOSTPORT%%]*}]"; else HOST="${HOSTPORT%%:*}"; fi

PASS=0 FAIL=0 WARN=0 SKIP=0
TMP="$(mktemp -d)" # mktemp -d даёт права 700: cookie не видны другим пользователям
trap 'rm -rf "$TMP"' EXIT
H="$TMP/headers" B="$TMP/body" JAR="$TMP/cookies"
CODE=""

ok() { PASS=$((PASS + 1)); printf '  ok      — %s\n' "$1"; }
bad() { FAIL=$((FAIL + 1)); printf '  ПРОВАЛ  — %s\n' "$1"; }
warn() { WARN=$((WARN + 1)); printf '  warn    — %s\n' "$1"; }
skip() { SKIP=$((SKIP + 1)); printf '  skip    — %s\n' "$1"; }

check() { # check "что проверено" команда...
  local name="$1"; shift
  if "$@"; then ok "$name"; else bad "$name"; fi
}

request() { # request адрес [опции curl...]: код в CODE, заголовки в $H, тело в $B
  local url="$1"; shift
  : >"$H"; : >"$B"
  CODE="$(curl -q -sg --max-time 20 -D "$H" -o "$B" -w '%{http_code}' "$@" "$url")"
}

status() { # status код "что проверено"
  if [ "$CODE" = "$1" ]; then ok "$2"; else bad "$2 (получен $CODE)"; fi
}

header() { # header имя: значения заголовка последнего ответа, по строке на каждое вхождение
  awk -v name="${1,,}" '{ sub(/\r$/, "") }
    tolower(substr($0, 1, length(name) + 1)) == name ":" {
      value = substr($0, length(name) + 2); sub(/^[ \t]+/, "", value); print value
    }' "$H"
}

# Без grep -q: он закрывает канал раньше времени, и pipefail выдаёт найденное за ненайденное.
match() { grep "$@" >/dev/null; }
has_no_store() { header Cache-Control | match -i 'no-store'; }

security_headers() { # security_headers "на чём"
  local name value got wrong="" count=0
  while IFS=$'\t' read -r name value; do
    count=$((count + 1))
    got="$(header "$name")"
    [ "$got" = "$value" ] || wrong="$wrong $name"
  done < <(sed -n 's/^add_header \([^ ]*\) "\(.*\)" always;$/\1\t\2/p' "$HEADERS_CONF")
  if [ "$count" -eq 0 ]; then
    bad "защитные заголовки на $1: не прочитан $HEADERS_CONF"
  elif [ -z "$wrong" ]; then
    ok "защитные заголовки на $1: $count, каждый один раз"
  else
    bad "защитные заголовки на $1: нет, повторяется или другое значение —$wrong"
  fi
}

version_hidden() { ! { header Server; cat "$B"; } | match -iE 'nginx/[0-9]'; }

finish() {
  echo
  local word="PASS" rc=0
  [ "$FAIL" -eq 0 ] || { word="FAIL"; rc=1; }
  echo "CHECK $word: ok $PASS, провалов $FAIL, предупреждений $WARN, пропущено $SKIP"
  exit "$rc"
}

echo "Страница и заголовки: $BASE"
request "$BASE/"
if [ "$CODE" = "000" ]; then
  if [ "$SCHEME" = "https" ]; then
    bad "сайт отвечает по https с действительным сертификатом (нет ответа)"
  else
    bad "сайт отвечает (нет ответа)"
  fi
  finish
fi
[ "$SCHEME" = "https" ] && ok "сертификат действителен"
status 200 "страница / отвечает 200"
security_headers "/"
check "версия nginx скрыта на /" version_hidden
ASSET="$(grep -oE '/assets/[A-Za-z0-9._-]+\.(js|css)' "$B" | head -n 1)"

request "$BASE/api/health/live"
status 200 "/api/health/live отвечает 200"
security_headers "/api/health/live"

if [ -n "$ASSET" ]; then
  request "$BASE$ASSET"
  status 200 "ассет $ASSET отвечает 200"
  security_headers "ассете"
else
  bad "на странице / не найден ассет /assets/*"
fi

request "$BASE/assets/check-site-missing.js"
status 404 "несуществующий ассет отвечает 404"
security_headers "ответе 404"
check "версия nginx скрыта на 404" version_hidden

for path in /api/docs /api/redoc /api/openapi.json; do
  request "$BASE$path"
  status 404 "$path закрыт (404)"
done

echo "API"
request "$BASE/api/health/ready"
status 200 "/api/health/ready отвечает 200"
check "/api/health/ready: status ok" grep -qE '"status": ?"ok"' "$B"

request "$BASE/api/orders"
status 401 "/api/orders без входа — 401"

request "$BASE/api/auth/me"
status 401 "/api/auth/me без входа — 401"
check "no-store на /api/auth/me без входа" has_no_store

request "$BASE/api/auth/demo" -X POST -H "Origin: $FOREIGN_ORIGIN"
status 403 "демо-вход с чужим Origin — 403"

echo "Вход, заявка и счёт"
LOGGED_IN=0
request "$BASE/api/auth/demo" -X POST -H "Origin: $BASE" -c "$JAR"
if [ "$DEMO_OFF" -eq 1 ]; then
  status 404 "демо-вход выключен — 404"
  skip "cookie, заявка, счёт и выход: нужен демо-вход (--demo-off)"
else
  status 200 "демо-вход со своим Origin — 200"
  [ "$CODE" = "200" ] && LOGGED_IN=1
  [ "$LOGGED_IN" -eq 1 ] || skip "cookie, заявка, счёт и выход: демо-вход не удался"
fi

if [ "$LOGGED_IN" -eq 1 ]; then
  cookie_has() { header Set-Cookie | match -iE "$1"; }
  check "cookie сессии HttpOnly" cookie_has ';[[:space:]]*HttpOnly([[:space:]]*;|$)'
  check "cookie сессии SameSite=Lax" cookie_has ';[[:space:]]*SameSite=Lax([[:space:]]*;|$)'
  if [ "$SCHEME" = "https" ]; then
    check "cookie сессии Secure" cookie_has ';[[:space:]]*Secure([[:space:]]*;|$)'
    check "cookie сессии называется __Host-session" cookie_has '^__Host-session='
  fi

  request "$BASE/api/auth/me" -b "$JAR"
  status 200 "/api/auth/me после входа — 200"
  check "no-store на /api/auth/me" has_no_store

  request "$BASE/api/orders/$NUMBER" -b "$JAR"
  status 200 "заявка $NUMBER — 200"
  check "no-store на заявке" has_no_store
  check "заявка: total_kopecks 13178600, подобрано 9 из 10" python3 -c '
import json, sys
try:
    with open(sys.argv[1], encoding="utf-8") as f:
        o = json.load(f)
    got = (o["total_kopecks"], o["processed_count"], o["total_count"])
except (ValueError, KeyError, TypeError):
    sys.exit(1)
sys.exit(got != (13178600, 9, 10))' "$B"

  request "$BASE/api/orders/$MISSING" -b "$JAR"
  status 404 "несуществующая заявка — 404"
  request "$BASE/api/orders/$MISSING/invoice" -b "$JAR"
  status 404 "счёт несуществующей заявки — 404"

  request "$BASE/api/orders/$NUMBER/invoice" -b "$JAR"
  status 200 "счёт — 200"
  check "счёт: application/pdf" grep -qi '^application/pdf' <(header Content-Type)
  check "счёт: attachment" grep -qi '^attachment' <(header Content-Disposition)
  check "счёт совпадает с invoice-demo.pdf" cmp -s "$B" "$INVOICE"

  request "$BASE/api/orders/$NUMBER/invoice?state=received" -b "$JAR"
  status 404 "state=received: счёта нет — 404"

  # Jar не обновляется: старая cookie должна перестать действовать на сервере.
  request "$BASE/api/auth/logout" -X POST -H "Origin: $BASE" -b "$JAR"
  status 204 "выход — 204"
  request "$BASE/api/orders" -b "$JAR"
  status 401 "после выхода прежняя cookie — 401"
fi

if [ "$SCHEME" = "https" ]; then
  echo "Обход HTTPS"
  request "$BASE/"
  check "HSTS на /" match -iE '^max-age=[1-9][0-9]{6,}' <(header Strict-Transport-Security)
  request "http://$HOST/"
  if [[ "$CODE" =~ ^30[1278]$ ]] && header Location | match -i '^https://'; then
    ok "http:// перенаправляет на https"
  else
    warn "http:// не перенаправляет на https (код $CODE)"
  fi
  request "http://$HOST:8080/" --connect-timeout 5
  if [ "$CODE" = "000" ]; then
    ok "порт 8080 по HTTP не отвечает"
  elif [ "$CODE" = "308" ] && header Location | match -i "^https://$HOST/"; then
    ok "порт 8080 перенаправляет на https"
  else
    warn "порт 8080 отвечает по HTTP (код $CODE): обход прокси площадки"
  fi
fi

finish
