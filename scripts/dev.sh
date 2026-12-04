#!/usr/bin/env bash
# make dev: the API and the studio and kiosk workers as three Python processes, plus both SPAs via Vite (no
# Docker), GENAI_PROFILE=mock unless set. Works with macOS's bash 3.2. Kiosk http://127.0.0.1:5173, Studio http://127.0.0.1:5174/studio/.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
export GENAI_PROFILE="${GENAI_PROFILE:-mock}" PYTHONPATH="$ROOT:$ROOT/mock-server:$ROOT/packages/core/python:$ROOT/packages/library/python"
PY="${PY:-$ROOT/.venv/bin/python}"
# Logins and vendor keys from .env (decision 153): only these keys, so the Docker stack's database, storage and GenAI
# profile in the same file never reach make dev; a value already in the shell wins. DEV_ENV_FILE=/dev/null skips it.
DEV_ENV_KEYS="${DEV_ENV_KEYS:-PETPOP_STUDIO_PASSWORD PETPOP_STUDIO_USERS PETPOP_STAFF_TOKEN TRIPO_API_KEY TRIPO_API_URL}"
if [ -f "${DEV_ENV_FILE:-$ROOT/.env}" ]; then
  # shellcheck disable=SC2086
  eval "$("$PY" "$ROOT/scripts/env_pick.py" "${DEV_ENV_FILE:-$ROOT/.env}" $DEV_ENV_KEYS)"
fi
"$ROOT/scripts/stop.sh" --quiet   # a previous run's leftovers would hold the ports
EXITED="$(mktemp -t petpop-dev.XXXXXX)"
# Stop everything we started, Vite's node processes included (they run below npm, so kill the process group).
cleanup() { trap - EXIT INT TERM; rm -f "$EXITED"; kill 0 2>/dev/null || true; }
trap cleanup EXIT INT TERM
# Each process notes its own exit in $EXITED; the loop below watches that file.
start() { local name="$1"; shift; ( "$@" || true; echo "$name" >> "$EXITED" ) & }
start api "$PY" -m backend.api --port "${API_PORT:-8000}"
# The API creates the database; the workers start once it answers, so they never race it on a fresh var/.
for _ in $(seq 1 120); do
  curl -sf -o /dev/null "http://127.0.0.1:${API_PORT:-8000}/api/v1/health" && break
  [ -s "$EXITED" ] && break
  sleep 0.5
done
start "studio worker" "$PY" -m backend.worker --queue studio
start "kiosk worker" "$PY" -m backend.worker --queue kiosk
start customer bash -c 'cd apps/customer && exec npm run -s dev -- --port 5173'
start studio bash -c 'cd apps/studio && exec npm run -s dev -- --port 5174'
echo "PetPop dev: customer app http://127.0.0.1:5173 (kiosk mode: ?mode=kiosk)  studio http://127.0.0.1:5174/studio/  API http://127.0.0.1:${API_PORT:-8000}/api/v1/docs  (GenAI profile $GENAI_PROFILE)"
if [ -n "${PETPOP_STUDIO_USERS:-}" ]; then echo "Studio logins: PETPOP_STUDIO_USERS"
elif [ -n "${PETPOP_STUDIO_PASSWORD:-}" ]; then echo "Studio logins: operator, curator, admin; password PETPOP_STUDIO_PASSWORD (from your shell or .env)"
else echo "Studio logins: operator, curator, admin; password in var/.petpop_studio_password (set PETPOP_STUDIO_PASSWORD in .env to choose one)"; fi
# Run until any process exits, then stop the rest. A polling loop, not `wait -n`: macOS ships bash 3.2, which has
# no `wait -n` (it failed at once there and left the SPAs running without an API).
while [ ! -s "$EXITED" ]; do sleep 1; done
echo "PetPop dev: the $(head -1 "$EXITED") process stopped; stopping the rest (its error is above)" >&2
exit 1
