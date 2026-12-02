#!/usr/bin/env bash
# Run a command with PERSONAL_DATA_TEST_DSN pointing at a PostgreSQL server.
# If the variable is already set (CI), run the command as is. Otherwise start a
# throwaway local server in a temp directory and remove it afterwards.
set -euo pipefail

if [ -n "${PERSONAL_DATA_TEST_DSN:-}" ]; then
    exec "$@"
fi

command -v initdb >/dev/null 2>&1 || {
    echo "PostgreSQL 17 binaries not found (initdb). Run: brew install postgresql@17" >&2
    exit 1
}

DIR=$(mktemp -d)
cleanup() { pg_ctl -D "$DIR/data" -m immediate stop >/dev/null 2>&1 || true; rm -rf "$DIR"; }
trap cleanup EXIT

initdb -D "$DIR/data" -A trust -U postgres >/dev/null
pg_ctl -D "$DIR/data" -l "$DIR/log" -w -o "-c listen_addresses='' -c unix_socket_directories=$DIR" start >/dev/null
export PERSONAL_DATA_TEST_DSN="host=$DIR dbname=postgres user=postgres"
"$@"
