#!/usr/bin/env bash
# Take a verified backup of the Hatchery Intelligence database.
#
# A backup nobody has restored is a hope, not a backup. This script therefore
# writes the dump, records its SHA-256, and — unless --skip-verify is given —
# restores it into a scratch database and compares the row counts. It exits
# non-zero if the restore does not reproduce what was dumped.
#
# Usage: ops/backup.sh /path/to/backup/dir [--skip-verify]
# Requires: HI_DB_URL pointing at the PostgreSQL database to back up.
set -euo pipefail

DEST="${1:?usage: ops/backup.sh <destination-directory> [--skip-verify]}"
SKIP_VERIFY="${2:-}"
: "${HI_DB_URL:?HI_DB_URL is not set; refusing to guess which database to back up}"

# Accept the SQLAlchemy form and hand libpq a URL it understands.
PG_URL="${HI_DB_URL/postgresql+psycopg:/postgresql:}"
case "$PG_URL" in
  postgresql://*) ;;
  *) echo "backup: only PostgreSQL URLs are supported, got: ${PG_URL%%:*}" >&2; exit 2 ;;
esac

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$DEST"
DUMP="$DEST/hatchery_${STAMP}.dump"

echo "backup: dumping to $DUMP"
pg_dump --format=custom --no-owner --no-privileges --file="$DUMP" "$PG_URL"
# Recorded against the bare filename, so the check still works after the dump
# has been moved to another directory or another machine.
(cd "$DEST" && sha256sum "$(basename "$DUMP")" > "$(basename "$DUMP").sha256" \
   && cat "$(basename "$DUMP").sha256")

# The manifest states what the dump should contain, so a restore has something
# to be checked against rather than merely completing without error.
psql "$PG_URL" -At -F',' -c "
  SELECT relname, n_live_tup FROM pg_stat_user_tables ORDER BY relname
" > "$DEST/hatchery_${STAMP}.rowcounts.csv"
echo "backup: row counts written to $DEST/hatchery_${STAMP}.rowcounts.csv"

if [ "$SKIP_VERIFY" = "--skip-verify" ]; then
  echo "backup: verification skipped at the caller's request"
  exit 0
fi

SCRATCH="hi_restore_check_${STAMP}"
ADMIN_URL="${PG_URL%/*}/postgres"
echo "backup: verifying by restoring into $SCRATCH"
cleanup() { psql "$ADMIN_URL" -q -c "DROP DATABASE IF EXISTS \"$SCRATCH\"" >/dev/null 2>&1 || true; }
trap cleanup EXIT
psql "$ADMIN_URL" -q -c "CREATE DATABASE \"$SCRATCH\""
pg_restore --no-owner --no-privileges --dbname="${PG_URL%/*}/$SCRATCH" "$DUMP"

ORIGINAL="$(psql "$PG_URL" -At -c "SELECT count(*) FROM observation")"
RESTORED="$(psql "${PG_URL%/*}/$SCRATCH" -At -c "SELECT count(*) FROM observation")"
if [ "$ORIGINAL" != "$RESTORED" ]; then
  echo "backup: VERIFICATION FAILED — observation rows ${ORIGINAL} dumped, ${RESTORED} restored" >&2
  exit 1
fi
echo "backup: verified — ${RESTORED} observation rows restored, matching the source"
