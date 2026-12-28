#!/usr/bin/env bash
# Restore a Hatchery Intelligence backup into a named database.
#
# The target is named explicitly and must not already exist unless --force is
# given: an accidental restore over a live database is the failure mode a restore
# script most often causes, so it is made hard rather than convenient.
#
# Usage: ops/restore.sh <dump-file> <target-database> [--force]
set -euo pipefail

DUMP="${1:?usage: ops/restore.sh <dump-file> <target-database> [--force]}"
TARGET="${2:?usage: ops/restore.sh <dump-file> <target-database> [--force]}"
FORCE="${3:-}"
: "${HI_DB_URL:?HI_DB_URL is not set; it supplies the server to connect to}"

PG_URL="${HI_DB_URL/postgresql+psycopg:/postgresql:}"
ADMIN_URL="${PG_URL%/*}/postgres"

if [ -f "$DUMP.sha256" ]; then
  echo "restore: checking the recorded digest"
  (cd "$(dirname "$DUMP")" && sha256sum -c "$(basename "$DUMP").sha256")
else
  echo "restore: no .sha256 beside the dump; proceeding without an integrity check" >&2
fi

EXISTS="$(psql "$ADMIN_URL" -At -c \
  "SELECT 1 FROM pg_database WHERE datname = '$TARGET'")"
if [ -n "$EXISTS" ] && [ "$FORCE" != "--force" ]; then
  echo "restore: database '$TARGET' already exists. Pass --force to drop and recreate it." >&2
  exit 2
fi
if [ -n "$EXISTS" ]; then
  echo "restore: dropping existing '$TARGET' at the caller's request"
  psql "$ADMIN_URL" -q -c "DROP DATABASE \"$TARGET\""
fi

psql "$ADMIN_URL" -q -c "CREATE DATABASE \"$TARGET\""
pg_restore --no-owner --no-privileges --exit-on-error \
  --dbname="${PG_URL%/*}/$TARGET" "$DUMP"
echo "restore: complete. Row counts:"
psql "${PG_URL%/*}/$TARGET" -c \
  "SELECT relname, n_live_tup FROM pg_stat_user_tables ORDER BY relname"
