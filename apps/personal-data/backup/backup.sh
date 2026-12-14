#!/bin/sh
# Nightly pg_dump of the personal-data database, keeping the newest 14.
# A dump is written to *.tmp and renamed only when pg_dump succeeds, so a failed
# run never leaves a half-written backup and never deletes old ones.
set -u

DIR=/backups
KEEP=14
HOST=personal-data-postgres
export PGPASSWORD="${POSTGRES_PASSWORD:?POSTGRES_PASSWORD not set}"

log() { echo "[$(date '+%F %T')] $*"; }

dump() {
    out="$DIR/personal-data-$(date +%F).dump"
    if pg_dump -h "$HOST" -U personal_data -Fc personal_data > "$out.tmp"; then
        mv "$out.tmp" "$out"
        log "backup written: $(basename "$out")"
        ls -1t "$DIR"/personal-data-*.dump | tail -n +$((KEEP + 1)) | xargs -r rm --
    else
        rm -f "$out.tmp"
        log "ERROR: pg_dump failed"
    fi
}

seconds_until_0230() {
    now=$(date +%s)
    next=$(date -d "02:30" +%s)
    [ "$next" -le "$now" ] && next=$((next + 86400))
    echo $((next - now))
}

# The database accepts connections before the service has created its tables, and
# a dump taken then is empty but still counts as a backup.
migrated() {
    [ -n "$(psql -h "$HOST" -U personal_data -d personal_data -Atc 'SELECT 1 FROM schema_version LIMIT 1' 2>/dev/null)" ]
}

# First start (or a long outage): take a backup straight away if the newest is over a day old.
if [ -z "$(find "$DIR" -name 'personal-data-*.dump' -mtime -1 2>/dev/null)" ]; then
    until migrated; do sleep 5; done
    dump
fi

while true; do
    sleep "$(seconds_until_0230)"
    dump
done
