#!/bin/sh
# Dump the database and copy new media files once a day.
# The copies are on this server: also move ./backups somewhere else.
set -eu

run() {
    stamp=$(date +%Y-%m-%d_%H%M)
    target="/backups/db/$stamp.dump"
    mkdir -p /backups/db /backups/media
    # Write under another name first, so a broken dump never looks complete.
    pg_dump --format=custom --file="$target.part"
    pg_restore --list "$target.part" > /dev/null
    mv "$target.part" "$target"
    find /backups/db -name '*.dump' -mtime +"${KEEP_DAYS:-14}" -delete
    find /backups/db -name '*.part' -mmin +60 -delete
    cp -a -u /media/. /backups/media/
    echo "Backup finished: $target"
}

if [ "${1:-}" = now ]; then
    run
    exit
fi
while true; do
    run || echo 'Backup FAILED' >&2
    sleep 86400
done
