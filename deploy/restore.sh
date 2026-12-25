#!/bin/sh
# Replace the database with a dump: restore.sh /backups/db/NAME.dump
# Stop the web and daily services first.
set -eu
test -f "${1:?Name a dump file}"
pg_restore --clean --if-exists --no-owner --single-transaction --exit-on-error --dbname="$PGDATABASE" "$1"
echo "Restored $1"
