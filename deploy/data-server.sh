#!/bin/bash
# Keep the database and the files on another server. Run on the site's server:
#   deploy/data-server.sh setup DATA_IP SITE_IP   prepare the data server; the site is not touched
#   deploy/data-server.sh move                    copy the data there and switch the site to it
#   deploy/data-server.sh back                    copy the data back here and switch the site back
#   deploy/data-server.sh status                  show where the site reads its data from
# The two servers talk through an encrypted WireGuard tunnel.
set -euo pipefail
cd "$(dirname "$0")/.."

SITE_TUNNEL=10.77.0.1
DATA_TUNNEL=10.77.0.2
PORT=51820
REMOTE=/opt/varaq-data
IMAGE=postgres:16-alpine

say() { echo "== $*"; }
die() { echo "ERROR: $*" >&2; exit 1; }
get_env() { sed -n "s/^$1=//p" .env | tail -n 1; }
unset_env() { sed -i "/^$1=/d" .env; }
set_env() {
    unset_env "$1"
    # The file may lack a newline at its end.
    [ -z "$(tail -c 1 .env)" ] || echo >> .env
    echo "$1=$2" >> .env
}
is_split() { [ -n "$(get_env DATA_HOST)" ]; }

there() { ssh -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=15 "root@$DATA_IP" "$@"; }
# Run a command next to the compose file that owns the data on that server.
on() {
    if [ "$1" = data ]; then
        there "cd $REMOTE && $2"
    else
        COMPOSE_FILE=docker-compose.yml DATA_HOST='' bash -o pipefail -c "$2"
    fi
}
volume() { if [ "$1" = data ]; then echo varaq-data_media; else echo varaq_media; fi; }

# Everything in the database, in a fixed order, as one number.
database_sum() {
    on "$1" "docker compose exec -T db pg_dump -U varaq varaq" < /dev/null \
        | grep -Ev '^\\(un)?restrict ' | LC_ALL=C sort | sha256sum
}
files_sum() {
    on "$1" "docker run --rm -v $(volume "$1"):/data:ro $IMAGE sh -c 'cd /data && find . -type f -exec sha256sum {} +'" < /dev/null \
        | LC_ALL=C sort -k 2 | sha256sum
}

copy_data() {
    local from=$1 to=$2 dump
    dump="backups/db/move-$(date +%Y-%m-%d_%H%M%S).dump"
    mkdir -p backups/db
    say "Copying the database (a copy stays in $dump)"
    on "$from" "docker compose exec -T db pg_dump -U varaq --format=custom varaq" < /dev/null > "$dump"
    on "$to" "docker compose exec -T db sh -c 'dropdb -U varaq --if-exists --force varaq && createdb -U varaq varaq'" < /dev/null
    on "$to" "docker compose exec -T db pg_restore -U varaq -d varaq --exit-on-error --single-transaction" < "$dump"
    [ "$(database_sum "$from")" = "$(database_sum "$to")" ] || die 'The copied database is not the same.'

    say 'Copying covers and recordings'
    # The storage needs more than the usual 10 seconds to write everything down.
    on "$from" 'docker compose stop --timeout 90 storage' < /dev/null
    on "$to" 'docker compose stop --timeout 90 storage' < /dev/null
    on "$from" "docker run --rm -v $(volume "$from"):/data:ro $IMAGE tar -C /data -cf - ." < /dev/null \
        | on "$to" "docker run --rm -i -v $(volume "$to"):/data $IMAGE sh -c 'find /data -mindepth 1 -delete && tar -C /data -xf -'"
    [ "$(files_sum "$from")" = "$(files_sum "$to")" ] || die 'The copied files are not the same.'
    on "$to" 'docker compose up --detach --wait --wait-timeout 120 storage' < /dev/null
    say 'Both copies are the same'
}

start_site() {
    docker compose up --detach
    docker compose up --detach --wait --wait-timeout 180 web
    docker compose exec -T web python deploy/check_data.py < /dev/null
}

use_data_server() {
    set_env DATA_HOST "$DATA_TUNNEL"
    set_env COMPOSE_FILE docker-compose.yml:docker-compose.split.yml
}
use_this_server() {
    unset_env DATA_HOST
    unset_env COMPOSE_FILE
}

# If anything fails half way, go on with the data as it was before.
undo() {
    status=$?
    trap - EXIT
    set +e
    echo 'It did not finish. Starting the site again with the data where it was.' >&2
    "$BEFORE"
    docker compose up --detach
    exit "$status"
}

need_data_server() {
    DATA_IP=$(get_env DATA_SERVER)
    [ -n "$DATA_IP" ] || die 'Run "deploy/data-server.sh setup DATA_IP SITE_IP" first.'
    there true || die "Cannot log in to root@$DATA_IP with a key."
}

tunnel_config() { # own address, own key, other's public key, other's tunnel address, other's address
    cat <<CONF
[Interface]
Address = $1/24
ListenPort = $PORT
PrivateKey = $2
MTU = 1380

[Peer]
PublicKey = $3
AllowedIPs = $4/32
Endpoint = $5:$PORT
PersistentKeepalive = 25
CONF
}

setup() {
    DATA_IP=${1:?Give the address of the data server}
    local site_ip=${2:?Give the address of this server}
    [ "$(id -u)" = 0 ] || die 'Run this as root.'
    is_split && die 'The data is already on the data server.'
    there true || die "This server needs a key for the data server. Run:
  test -f ~/.ssh/id_ed25519 || ssh-keygen -t ed25519 -N '' -f ~/.ssh/id_ed25519
  ssh-copy-id root@$DATA_IP"
    [ "$(uname -m)" = "$(there uname -m)" ] || die 'The two servers have different processors.'
    DATA_HOST=$DATA_TUNNEL COMPOSE_FILE=docker-compose.yml:docker-compose.split.yml docker compose config --quiet \
        || die 'Docker Compose on this server is too old; 2.24.4 or newer is needed.'

    say 'Installing what is missing'
    local get_wg='command -v wg > /dev/null || { apt-get update -q && DEBIAN_FRONTEND=noninteractive apt-get install -yq wireguard-tools; }'
    bash -c "$get_wg" < /dev/null
    there "$get_wg" < /dev/null
    there 'docker compose version > /dev/null 2>&1 || { apt-get update -q && if command -v docker > /dev/null; then
        DEBIAN_FRONTEND=noninteractive apt-get install -yq docker-compose-v2 || apt-get install -yq docker-compose-plugin
        else DEBIAN_FRONTEND=noninteractive apt-get install -yq docker.io docker-compose-v2; fi; }' < /dev/null
    there 'systemctl enable --now docker' < /dev/null

    say 'Connecting the two servers'
    local make_key='umask 077; mkdir -p /etc/wireguard; test -s /etc/wireguard/varaq.key || wg genkey > /etc/wireguard/varaq.key; cat /etc/wireguard/varaq.key'
    local site_key data_key
    site_key=$(bash -c "$make_key")
    data_key=$(there "$make_key" < /dev/null)
    (umask 077; tunnel_config $SITE_TUNNEL "$site_key" "$(wg pubkey <<< "$data_key")" $DATA_TUNNEL "$DATA_IP" > /etc/wireguard/varaq.conf)
    tunnel_config $DATA_TUNNEL "$data_key" "$(wg pubkey <<< "$site_key")" $SITE_TUNNEL "$site_ip" \
        | there 'umask 077; cat > /etc/wireguard/varaq.conf'
    # Docker can only listen on the tunnel's address once the tunnel is there.
    there 'mkdir -p /etc/systemd/system/docker.service.d && cat > /etc/systemd/system/docker.service.d/varaq.conf && systemctl daemon-reload' <<'UNIT'
[Unit]
Wants=wg-quick@varaq.service
After=wg-quick@varaq.service
UNIT
    local open='if command -v ufw > /dev/null && ufw status | grep -q "^Status: active"; then ufw allow proto udp from OTHER to any port PORT; fi'
    open=${open/PORT/$PORT}
    bash -c "${open/OTHER/$DATA_IP}" < /dev/null
    there "${open/OTHER/$site_ip}" < /dev/null
    local start='systemctl enable wg-quick@varaq && systemctl restart wg-quick@varaq'
    bash -c "$start"
    there "$start" < /dev/null
    local try
    for try in $(seq 15); do
        ping -c 1 -W 2 $DATA_TUNNEL > /dev/null 2>&1 && break
        [ "$try" -lt 15 ] || die "The servers cannot reach each other over UDP port $PORT. Open it in the firewall of both providers, then run setup again."
        sleep 1
    done

    say 'Starting the database and the storage on the data server'
    tar -cf - docker-compose.yml docker-compose.data.yml deploy/storage.sh \
        | there "mkdir -p $REMOTE && tar -C $REMOTE -xf -"
    {
        grep -E '^(DOMAIN|DB_PASSWORD|MINIO_ACCESS_KEY|MINIO_SECRET_KEY)=' .env
        echo "DATA_BIND=$DATA_TUNNEL"
        echo COMPOSE_FILE=docker-compose.data.yml
    } | there "umask 077; cat > $REMOTE/.env"
    # Docker Hub refuses some servers, so the images come from here.
    local image
    for image in $(DATA_BIND=$DATA_TUNNEL docker compose -f docker-compose.data.yml config --images); do
        there "docker image inspect $image > /dev/null 2>&1" < /dev/null \
            || docker save "$image" | gzip -1 | there 'gunzip | docker load'
    done
    on data 'docker compose up --detach --wait --wait-timeout 120' < /dev/null
    docker compose exec -T backup pg_isready -h $DATA_TUNNEL < /dev/null
    docker compose exec -T backup wget -q -O /dev/null "http://$DATA_TUNNEL:8333/status" < /dev/null
    set_env DATA_SERVER "$DATA_IP"
    say 'Ready. The site still uses the data on this server. Next: deploy/data-server.sh move'
}

move() {
    is_split && die 'The data is already on the data server.'
    need_data_server
    docker compose exec -T web python deploy/check_data.py < /dev/null \
        || die 'Update the site first: docker compose up --detach --build'
    on data 'docker compose up --detach --wait --wait-timeout 120' < /dev/null
    local need free
    need=$(docker run --rm -v varaq_media:/data:ro $IMAGE du -sk /data < /dev/null | cut -f 1)
    free=$(there 'df -Pk /var/lib/docker' < /dev/null | awk 'NR == 2 {print $4}')
    [ "$free" -gt $((need + 2097152)) ] || die "The data server has too little space: $((free / 1024)) MB free."

    say 'Stopping the site'
    BEFORE=use_this_server
    trap undo EXIT
    docker compose stop web daily backup
    copy_data site data
    say 'Switching the site to the data server'
    use_data_server
    start_site
    trap - EXIT
    on site 'docker compose stop --timeout 90 db storage'
    say 'Done. The old data is still on this server, unused.'
}

back() {
    is_split || die 'The data is already on this server.'
    need_data_server
    say 'Stopping the site'
    BEFORE=use_data_server
    trap undo EXIT
    docker compose stop web daily backup
    on site 'docker compose up --detach --wait --wait-timeout 120 db storage'
    copy_data data site
    say 'Switching the site to this server'
    use_this_server
    start_site
    trap - EXIT
    say 'Done. The data server still has its copy, unused.'
}

status() {
    if is_split; then echo "Data server: $(get_env DATA_SERVER)"; else echo 'The data is on this server.'; fi
    docker compose exec -T web python deploy/check_data.py < /dev/null
    docker compose ps --all
}

test -f .env || die 'There is no .env file here.'
[ -z "$(docker ps --all --quiet --filter label=com.docker.compose.project=ketabch)" ] || die 'This server still runs under the old name. Run deploy/rename-to-varaq.sh first.'
case "${1:-}" in
    setup) setup "${@:2}" ;;
    move | back | status) "$1" ;;
    *) sed -n '2,7s/^# \{0,1\}//p' "$0"; exit 1 ;;
esac
