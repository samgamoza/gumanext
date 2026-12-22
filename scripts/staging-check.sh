#!/usr/bin/env bash
# Check a staging server after setup or an update. Run on the server, in the repo folder.
#
#   bash scripts/staging-check.sh                 containers, database migrations, the three public addresses
#   bash scripts/staging-check.sh --migrations    also prove the newest migrations roll back and reapply on
#                                                 PostgreSQL, in a scratch database (the real data is not touched)
#   bash scripts/staging-check.sh --smoke         also run the end-to-end smoke test (creates one business,
#                                                 publishes its site, then archives it)
#
# Exits non-zero if any check fails.
set -uo pipefail
cd "$(dirname "$0")/.."

RUN_MIGRATIONS=false; RUN_SMOKE=false
for arg in "$@"; do
  case "$arg" in
    --migrations) RUN_MIGRATIONS=true ;;
    --smoke) RUN_SMOKE=true ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

DOCKER="docker"; docker info >/dev/null 2>&1 || DOCKER="sudo docker"
env_value() { grep "^$1=" .env | head -n1 | cut -d= -f2-; }
DOMAIN="$(env_value STAGING_DOMAIN)"
INSECURE=()
[ "$(env_value STAGING_TLS)" = "internal" ] && INSECURE=(-k)   # Caddy's own CA is not in the system store
CURL_OPTS=(-sS --max-time 20 -o /dev/null -w '%{http_code}' "${INSECURE[@]}")

FAILED=0
pass() { echo "PASS  $1"; }
fail() { echo "FAIL  $1"; FAILED=1; }
check() { if "${@:2}" >/dev/null 2>&1; then pass "$1"; else fail "$1"; fi; }

echo "== Containers"
for service in postgres redis api worker portal sites edge; do
  state="$($DOCKER compose ps --format '{{.State}}' "$service" 2>/dev/null | head -n1)"
  if [ "$state" = "running" ]; then pass "$service is running"; else fail "$service is ${state:-not started}"; fi
done
migrate_exit="$($DOCKER compose ps -a --format '{{.ExitCode}}' migrate 2>/dev/null | head -n1)"
if [ "$migrate_exit" = "0" ]; then pass "migrate finished (migrations applied, demo drafts seeded)"
else fail "migrate exit code: ${migrate_exit:-unknown}  (docker compose logs migrate)"; fi

echo "== Database"
current="$($DOCKER compose exec -T api alembic current 2>/dev/null | grep -o '^[0-9a-z_]*' | head -n1)"
head_rev="$($DOCKER compose exec -T api alembic heads 2>/dev/null | grep -o '^[0-9a-z_]*' | head -n1)"
if [ -n "$current" ] && [ "$current" = "$head_rev" ]; then pass "schema is at the newest migration ($current)"
else fail "schema is at '${current:-?}', newest migration is '${head_rev:-?}'"; fi
check "models and schema agree (alembic check)" $DOCKER compose exec -T api alembic check

echo "== Public addresses"
expect() {  # expect <label> <url> <code>...
  local label="$1" url="$2" code; shift 2
  code="$(curl "${CURL_OPTS[@]}" "$url" 2>/dev/null)"
  for want in "$@"; do [ "$code" = "$want" ] && { pass "$label ($code)"; return; }; done
  fail "$label: got ${code:-no answer} from $url"
}
expect "API is up"                    "https://api.${DOMAIN}/healthz" 200
expect "API reaches the database"     "https://api.${DOMAIN}/api/v1/health/ready" 200
expect "portal landing page"          "https://${DOMAIN}/" 200
expect "portal sign-in page"          "https://${DOMAIN}/login" 200
expect "site server answers"          "https://sites.${DOMAIN}/" 200 403 404
expect "plain HTTP redirects to HTTPS" "http://${DOMAIN}/" 301 308
robots="$(curl -sSI --max-time 20 "${INSECURE[@]}" "https://${DOMAIN}/" 2>/dev/null | tr -d '\r' | grep -i '^x-robots-tag:')"
if echo "$robots" | grep -qi noindex; then pass "search engines are told not to index staging"
else fail "X-Robots-Tag: noindex header is missing"; fi

echo "== Not exposed"
for port in 5432 6379 8025 8000 3000 8080; do
  if $DOCKER compose ps --format '{{.Ports}}' | tr ',' '\n' | grep -E "(0\.0\.0\.0|\[::\]):${port}->" >/dev/null; then
    fail "port ${port} is published to the network"
  else pass "port ${port} is not published to the network"; fi
done

if $RUN_MIGRATIONS; then
  echo "== Migration round trip on PostgreSQL (scratch database)"
  PG_USER="$(env_value POSTGRES_USER)"; PG_USER="${PG_USER:-gumanext}"
  PG_PASS="$(env_value POSTGRES_PASSWORD)"
  SCRATCH="gumanext_migration_check"
  SCRATCH_URL="postgresql+psycopg://${PG_USER}:${PG_PASS}@postgres:5432/${SCRATCH}"
  psql_admin() { $DOCKER compose exec -T postgres psql -U "$PG_USER" -d postgres -v ON_ERROR_STOP=1 -c "$1"; }
  alembic_scratch() { $DOCKER compose exec -T -e DATABASE_URL="$SCRATCH_URL" api alembic "$@"; }
  psql_admin "DROP DATABASE IF EXISTS ${SCRATCH}" >/dev/null 2>&1
  if psql_admin "CREATE DATABASE ${SCRATCH}" >/dev/null 2>&1 \
     && $DOCKER compose exec -T postgres psql -U "$PG_USER" -d "$SCRATCH" -v ON_ERROR_STOP=1 \
          -f /docker-entrypoint-initdb.d/01-init.sql >/dev/null 2>&1; then
    check "upgrade an empty database to the newest migration" alembic_scratch upgrade head
    check "roll back to 0016 (before this release's migrations)" alembic_scratch downgrade 0016
    check "upgrade again to the newest migration"              alembic_scratch upgrade head
    check "models and schema agree afterwards"                 alembic_scratch check
  else
    fail "could not create the scratch database"
  fi
  psql_admin "DROP DATABASE IF EXISTS ${SCRATCH}" >/dev/null 2>&1
fi

if $RUN_SMOKE; then
  echo "== Smoke test"
  # The test file is not in the image, so it is piped in; it talks to the API inside the container.
  if $DOCKER compose exec -T api python - --api http://127.0.0.1:8000 \
       --email "$(env_value FIRST_ADMIN_EMAIL)" --password "$(env_value FIRST_ADMIN_PASSWORD)" \
       < tests/e2e/smoke_test.py; then pass "smoke test"; else fail "smoke test"; fi
fi

echo
if [ "$FAILED" = "0" ]; then echo "All checks passed."; else echo "Some checks FAILED."; fi
exit "$FAILED"
