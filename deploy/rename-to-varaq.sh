#!/bin/bash
# Give a server that was installed under the old name, ketabch, the name varaq:
# containers, network, volumes, database, its user, the tunnel and the folder on
# the data server. Run once on the site's server, as root, after "git pull":
#   deploy/rename-to-varaq.sh         rename; the site is closed for a few minutes
#   deploy/rename-to-varaq.sh undo    return to the old name, if it was cut off half way
# The covers and recordings are moved, not copied, so they need no free space.
# The old database stays, unused, until you remove it.
set -euo pipefail

OLD=ketabch
NEW=varaq
IMAGE=postgres:16-alpine
STATE=.rename-in-progress

say() { echo "== $*"; }
die() { echo "ERROR: $*" >&2; exit 1; }
get_env() { sed -n "s/^$1=//p" .env | tail -n 1; }
containers() { docker ps --all --quiet --filter "label=com.docker.compose.project=$1"; }
running() { docker ps --quiet --filter "label=com.docker.compose.project=$1"; }
has_volume() { docker volume inspect "$1" > /dev/null 2>&1; }
place() { docker volume inspect --format '{{.Mountpoint}}' "$1"; }
is_empty() { [ -z "$(ls -A "${1:?}")" ]; }

# --- The parts below run on either server; "suffix" is "" or "-data". ---

new_volume() { # suffix, volume
    has_volume "$NEW$1_$2" || docker volume create --label "com.docker.compose.project=$NEW$1" \
        --label "com.docker.compose.volume=$2" "$NEW$1_$2" > /dev/null
}

# Run commands against the database in a volume, reachable by nobody else.
with_database() { # volume, commands
    docker run --rm --network none --volume "$1:/var/lib/postgresql/data" --user postgres --entrypoint sh $IMAGE -euc "
        pg_ctl start --silent --wait --log /tmp/log --options \"-c listen_addresses=''\" > /dev/null || { cat /tmp/log >&2; exit 1; }
        $2
        pg_ctl stop --silent --wait --mode fast > /dev/null" < /dev/null
}

part_check() { # suffix
    local kind books need free
    [ "$(id -u)" = 0 ] || die 'Run this as root.'
    [ -n "$(containers "$OLD$1")" ] || return 0
    docker image inspect $IMAGE > /dev/null || die "The image $IMAGE is missing."
    for kind in db-data media; do
        has_volume "$OLD$1_$kind" || die "The volume $OLD$1_$kind is missing."
        [ -d "$(place "$OLD$1_$kind")" ] || die "The volume $OLD$1_$kind cannot be reached as a folder."
    done
    need=$(du -sk "$(place "$OLD$1_db-data")" | cut -f 1)
    free=$(df -Pk "$(place "$OLD$1_db-data")" | awk 'NR == 2 {print $4}')
    [ "$free" -gt $((need + 1048576)) ] || die "Too little free space: $((free / 1024)) MB, and $((need / 1024 + 1024)) MB are needed."
    # An ordinary "docker compose up" after the pull leaves an empty new site behind.
    if has_volume "$NEW$1_db-data" && ! is_empty "$(place "$NEW$1_db-data")"; then
        running "$NEW$1" | xargs --no-run-if-empty docker stop --time 90 > /dev/null
        books=$(with_database "$NEW$1_db-data" "
            if [ \"\$(psql -U $NEW -d $NEW -tAc \"SELECT to_regclass('books') IS NOT NULL\")\" = t ]; then
                psql -U $NEW -d $NEW -tAc 'SELECT count(*) FROM books'
            else echo 0; fi")
        [ "$books" = 0 ] || die "There is already a database named $NEW$1 with $books books. Nothing was changed; ask before going on."
    fi
}

part_stop() { # suffix
    [ -n "$(containers "$OLD$1")" ] || return 0
    [ -f "/root/.$OLD$1-running" ] || running "$OLD$1" > "/root/.$OLD$1-running"
    running "$OLD$1" | xargs --no-run-if-empty docker stop --time 90 > /dev/null
}

move_files() { # from folder, to folder
    find "${1:?}" -mindepth 1 -maxdepth 1 -exec mv --target-directory="${2:?}" {} +
}

part_volumes() { # suffix
    local kind from to
    [ -n "$(containers "$OLD$1")" ] || return 0
    containers "$NEW$1" | xargs --no-run-if-empty docker rm --force > /dev/null
    for kind in db-data caddy-data; do
        has_volume "$OLD$1_$kind" || continue
        new_volume "$1" $kind
        from=$(place "$OLD$1_$kind")
        to=$(place "$NEW$1_$kind")
        find "${to:?}" -mindepth 1 -delete
        cp --archive "$from/." "$to/"
    done
    # The user cannot rename itself, so another one does it.
    with_database "$NEW$1_db-data" "
        psql -qU $OLD -d postgres -c 'CREATE ROLE renaming SUPERUSER LOGIN'
        for name in \$(psql -U renaming -d postgres -tAc \"SELECT datname FROM pg_database WHERE datname LIKE '$OLD%'\"); do
            psql -qU renaming -d postgres -c \"ALTER DATABASE \\\"\$name\\\" RENAME TO \\\"$NEW\${name#$OLD}\\\"\"
        done
        psql -qU renaming -d postgres -c 'ALTER ROLE $OLD RENAME TO $NEW'
        psql -qU $NEW -d postgres -c 'DROP ROLE renaming'"
    new_volume "$1" media
    from=$(place "$OLD$1_media")
    to=$(place "$NEW$1_media")
    find "${to:?}" -mindepth 1 -delete
    chown --reference="$from" "$to"
    # From here on, everything in the new volume came from the old one.
    touch "/root/.$OLD$1-moving"
    move_files "$from" "$to"
}

part_tunnel() { # from name, to name
    local units=/etc/systemd/system/docker.service.d
    [ -f "/etc/wireguard/$1.conf" ] || return 0
    systemctl disable --now "wg-quick@$1"
    mv "/etc/wireguard/$1.conf" "/etc/wireguard/$2.conf"
    [ ! -f "/etc/wireguard/$1.key" ] || mv "/etc/wireguard/$1.key" "/etc/wireguard/$2.key"
    if [ -f "$units/$1.conf" ]; then
        mv "$units/$1.conf" "$units/$2.conf"
        sed -i "s/wg-quick@$1/wg-quick@$2/" "$units/$2.conf"
        systemctl daemon-reload
    fi
    systemctl enable --now "wg-quick@$2"
}

part_undo() { # suffix
    [ -n "$(containers "$OLD$1")" ] || return 0
    running "$NEW$1" | xargs --no-run-if-empty docker stop --time 90 > /dev/null
    containers "$NEW$1" | xargs --no-run-if-empty docker rm > /dev/null
    if [ -f "/root/.$OLD$1-moving" ]; then
        move_files "$(place "$NEW$1_media")" "$(place "$OLD$1_media")"
    fi
    part_tunnel $NEW $OLD
    if [ -f "/root/.$OLD$1-running" ]; then
        xargs --no-run-if-empty docker start < "/root/.$OLD$1-running" > /dev/null
    fi
    rm -f "/root/.$OLD$1-moving" "/root/.$OLD$1-running"
}

part_finish() { # suffix
    [ -n "$(containers "$OLD$1")" ] || return 0
    containers "$OLD$1" | xargs docker rm > /dev/null
    docker network ls --quiet --filter "label=com.docker.compose.project=$OLD$1" | xargs --no-run-if-empty docker network rm > /dev/null
    # Only when nothing is left in it.
    ! is_empty "$(place "$OLD$1_media")" || docker volume rm "$OLD$1_media" > /dev/null
    rm -f "/root/.$OLD$1-moving" "/root/.$OLD$1-running"
}

part_sum() { # project, user: everything in the database as one number
    local db
    db=$(docker ps --quiet --filter "label=com.docker.compose.project=$1" --filter label=com.docker.compose.service=db)
    docker exec "$db" pg_dump --username "$2" --no-owner --no-privileges "$2" < /dev/null \
        | grep -Ev '^\\(un)?restrict ' | LC_ALL=C sort | sha256sum
}

if [ "${1:-}" = part ]; then
    "part_$2" "${@:3}"
    exit
fi

# --- From here on: the site's server only. ---

cd "$(dirname "$0")/.."
test -f .env || die 'There is no .env file here.'
DATA_IP=$(get_env DATA_SERVER)
IS_SPLIT=$(get_env DATA_HOST)
there() { ssh -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=15 "root@$DATA_IP" "$@"; }
on_data() { [ -z "$DATA_IP" ] || there "bash -s -- part $*" < deploy/rename-to-varaq.sh; }
data_sum() { # name
    if [ -n "$IS_SPLIT" ]; then on_data sum "$1-data" "$1"; else part_sum "$1" "$1"; fi
}

undo() {
    trap - EXIT
    set +e
    say 'Returning to the old name'
    on_data undo -data
    part_undo ''
    rm -f $STATE
    say 'The site runs again under the old name, with its data as it was.'
}
cut_off() { echo 'It did not finish.' >&2; undo >&2; exit 1; }

[ "$(id -u)" = 0 ] || die 'Run this as root.'
[ -n "$(containers $OLD)" ] || { say 'Nothing to do: this server already uses the new name.'; exit; }
! pgrep -f 'deploy/(data-server|domain)\.sh' > /dev/null || die 'Another deploy script is still running. Wait until it has finished.'
if [ -n "$DATA_IP" ] && ! there true < /dev/null; then
    [ -z "$IS_SPLIT" ] || die "The site's data is on $DATA_IP, which does not answer. Nothing was changed."
    say "The data server $DATA_IP does not answer, and the site does not use it. Going on without it."
    DATA_IP=''
fi
case "${1:-}" in
    undo) undo; exit ;;
    '') ;;
    *) sed -n '2,8s/^# \{0,1\}//p' "$0"; exit 1 ;;
esac
[ ! -f $STATE ] || die 'An earlier run was cut off. First run: deploy/rename-to-varaq.sh undo'

say 'Checking'
part_check ''
on_data check -data
docker compose config --quiet

say 'Building the new version (the site is still open)'
docker compose build

say 'Closing the site'
touch $STATE
trap cut_off EXIT
running $OLD > "/root/.$OLD-running"
for service in web daily backup; do
    docker ps --quiet --filter "label=com.docker.compose.project=$OLD" --filter "label=com.docker.compose.service=$service"
done | xargs --no-run-if-empty docker stop > /dev/null
before=$(data_sum $OLD)

say 'Giving the data its new name'
part_stop ''
part_volumes ''
on_data stop -data
on_data volumes -data
on_data tunnel $OLD $NEW
part_tunnel $OLD $NEW
if [ -n "$DATA_IP" ] && there 'test -d /opt/ketabch-data' < /dev/null; then
    # The old folder stays until the end: the old containers read a file in it.
    there 'mkdir -p /opt/varaq-data && cp --archive /opt/ketabch-data/.env /opt/varaq-data/' < /dev/null
    tar -cf - docker-compose.yml docker-compose.data.yml deploy/storage.sh | there 'tar -C /opt/varaq-data -xf -'
    there 'cd /opt/varaq-data && docker compose up --detach --wait --wait-timeout 180' < /dev/null
fi

say 'Opening the site'
[ -n "$IS_SPLIT" ] || docker compose up --detach --wait --wait-timeout 180 db
after=$(data_sum $NEW)
[ "$before" = "$after" ] || die 'The database is not the same as before.'
docker compose up --detach
docker compose up --detach --wait --wait-timeout 180 web
docker compose exec -T web python deploy/check_data.py < /dev/null

trap - EXIT
part_finish ''
on_data finish -data
rm -f $STATE
docker compose ps --all
say "Done. The old database is still here, unused. When the site has worked for a few days:"
echo "   docker volume rm ${OLD}_db-data ${OLD}_caddy-data; docker image rm $OLD-web"
[ -z "$DATA_IP" ] || echo "   ssh root@$DATA_IP 'docker volume rm $OLD-data_db-data; rm -r /opt/ketabch-data'"
