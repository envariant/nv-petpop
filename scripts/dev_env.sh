#!/usr/bin/env bash
# Run a command with the logins and vendor keys from .env (decision 153): `scripts/dev_env.sh python -m backend.api`.
# make dev sources it; make api and make worker run through it. Only DEV_ENV_KEYS are loaded, so the Docker stack's
# database, storage and GenAI profile in the same file never reach a local run; a value already in the shell wins.
# DEV_ENV_FILE=/dev/null skips the file.
_dev_env_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEV_ENV_KEYS="${DEV_ENV_KEYS:-PETPOP_STUDIO_PASSWORD PETPOP_STUDIO_USERS PETPOP_STAFF_TOKEN TRIPO_API_KEY TRIPO_API_URL}"
if [ -f "${DEV_ENV_FILE:-$_dev_env_root/.env}" ]; then
  # shellcheck disable=SC2086
  eval "$("${PY:-$_dev_env_root/.venv/bin/python}" "$_dev_env_root/scripts/env_pick.py" "${DEV_ENV_FILE:-$_dev_env_root/.env}" $DEV_ENV_KEYS)"
fi
# run as a command (not sourced): exec it
if [ "${BASH_SOURCE[0]}" = "$0" ] && [ $# -gt 0 ]; then exec "$@"; fi
