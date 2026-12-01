#!/usr/bin/env bash
# Set one variable in the server's .env without it appearing on screen, in shell
# history or on a command line, then recreate the services that use it.
#
# Run from your own machine, in a real terminal:
#   scripts/set-server-secret.sh VARIABLE [service...]
#   scripts/set-server-secret.sh OPENROUTER_API_KEY bede-core
#
# The variable must be listed in .env.example. The server address comes from
# .claude/server-test.local (SERVER_USER, SERVER_HOST), which is not committed.
set -euo pipefail

die() { echo "$*" >&2; exit 1; }

ROOT=$(cd "$(dirname "$0")/.." && pwd)

[ $# -ge 1 ] || die "Usage: $0 VARIABLE [service...]"
VAR=$1; shift
SERVICES="$*"

# Both are placed in the remote command, so keep them to safe characters.
[[ $VAR =~ ^[A-Z][A-Z0-9_]*$ ]] || die "Not a variable name: $VAR"
[[ $SERVICES =~ ^[a-zA-Z0-9_\ -]*$ ]] || die "Not a service name: $SERVICES"
grep -q "^#\{0,1\} *$VAR=" "$ROOT/.env.example" ||
    die "$VAR is not in .env.example; check the spelling or add it there first."

CONFIG="$ROOT/.claude/server-test.local"
[ -f "$CONFIG" ] || die "Missing $CONFIG (see server-test.local.example)."
# shellcheck disable=SC1090
. "$CONFIG"
: "${SERVER_USER:?not set in $CONFIG}" "${SERVER_HOST:?not set in $CONFIG}"

read -rsp "New value for $VAR (hidden): " VALUE; echo
[ -n "$VALUE" ] || die "Empty value; nothing changed."
# Compose would treat these as quoting or a comment and store something else.
case $VALUE in
    \"* | \'* | *' #'* | ' '* | *' ')
        die "Value starts with a quote, has ' #' or has outer spaces; edit .env by hand." ;;
esac

read -r -d '' REMOTE <<'EOF' || true
set -eu
cd ~/home-server-stack
IFS= read -r VALUE
COMPOSE=$(sed -n 's/^COMPOSE := //p' Makefile)

known=$($COMPOSE config --services)
for s in $SERVICES; do
    printf '%s\n' "$known" | grep -qx -- "$s" || { echo "No such service: $s; nothing changed."; exit 1; }
done

if [ "$VAR" = OPENROUTER_API_KEY ]; then
    # curl reads the header from stdin, keeping the key out of the process list.
    reply=$(printf 'header = "Authorization: Bearer %s"\n' "$VALUE" |
        curl -s -K - -w '\n%{http_code}' https://openrouter.ai/api/v1/key)
    code=$(printf '%s\n' "$reply" | tail -n 1)
    [ "$code" = 200 ] || { echo "OpenRouter rejected that key (HTTP $code); nothing changed."; exit 1; }
    printf '%s\n' "$reply" | grep -oE '"(expires_at|limit|limit_remaining|limit_reset)":[^,}]*' || true
fi

# Compose interpolates .env, so a literal dollar sign is written as two.
VALUE=$(printf '%s\n' "$VALUE" | sed 's/\$/$$/g')

umask 077
trap 'rm -f .env.new' EXIT
cp -p .env .env.new    # keeps the file's permissions
{ grep -v "^$VAR=" .env || true; printf '%s=%s\n' "$VAR" "$VALUE"; } > .env.new
mv .env.new .env
echo "Saved $VAR."

if [ -n "$SERVICES" ]; then
    $COMPOSE up -d --no-deps $SERVICES
else
    echo "No service named, so nothing was recreated."
fi
EOF

printf '%s\n' "$VALUE" |
    ssh "$SERVER_USER@$SERVER_HOST" "VAR=$VAR; SERVICES='$SERVICES'
$REMOTE"
