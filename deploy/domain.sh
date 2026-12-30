#!/bin/bash
# Move the site to another domain. Run on the site's server:
#   deploy/domain.sh example.com
# First point three DNS records at this server: example.com, www.example.com and
# files.example.com. The domain before it goes on working: its pages lead to the
# new one, and apps that still know the old address keep their connection.
set -euo pipefail
cd "$(dirname "$0")/.."
REMOTE=/opt/varaq-data

say() { echo "== $*"; }
die() { echo "ERROR: $*" >&2; exit 1; }
get_env() { sed -n "s/^$1=//p" .env | tail -n 1; }
set_env() {
    sed -i "/^$1=/d" .env
    # The file may lack a newline at its end.
    [ -z "$(tail -c 1 .env)" ] || echo >> .env
    echo "$1=$2" >> .env
}
address() { getent ahostsv4 "$1" | awk 'NR == 1 {print $1}' || true; }

test -f .env || die 'There is no .env file here.'
new=${1:-}
[[ $new =~ ^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z][a-z0-9-]*$ ]] || die 'Give the domain alone, in small letters: deploy/domain.sh example.com'
[ -z "$(docker ps --all --quiet --filter label=com.docker.compose.project=ketabch)" ] || die 'This server still runs under the old name. Run deploy/rename-to-varaq.sh first.'
old=$(get_env DOMAIN)
[ -n "$old" ] || die 'DOMAIN is not set in .env.'
! pgrep -f 'data-server\.sh (setup|move|back)' > /dev/null || die 'deploy/data-server.sh is still running. Wait until it has finished.'

say 'Checking the DNS records'
here=$(address "${old}")
[ -n "$here" ] || die "Cannot find the address of $old."
wrong=0
for name in "$new" "www.$new" "files.$new"; do
    found=$(address "$name")
    echo "$name -> ${found:-nothing}"
    [ "$found" = "$here" ] || wrong=1
done
[ "$wrong" = 0 ] || die "All three must be A records to $here, with no proxy in front (in Cloudflare: "DNS only"). New records can take a while to be seen. Nothing was changed."

DATA_IP=$(get_env DATA_SERVER)
if [ -n "$DATA_IP" ]; then
    say 'Telling the data server'
    # The storage lets only the site's own address read files from a script.
    if ! ssh -o BatchMode=yes -o ConnectTimeout=15 "root@$DATA_IP" \
        "cd $REMOTE && sed -i 's/^DOMAIN=.*/DOMAIN=$new/' .env && docker compose up --detach --wait --wait-timeout 120" < /dev/null; then
        [ -z "$(get_env DATA_HOST)" ] || die 'The data server did not take the new domain. The site was not changed.'
        echo 'The data server does not answer, and the site does not use it. Going on.'
    fi
fi

if [ "$new" != "$old" ]; then
    say "Switching from $old to $new"
    cp -p .env .env.before-domain
    set_env DOMAIN "$new"
    set_env OLD_DOMAIN "$old"
fi
docker compose up --detach --build
docker compose up --detach --wait --wait-timeout 180 web

say 'Waiting for the HTTPS certificates'
for name in "$new/healthz" "files.$new/"; do
    for try in $(seq 30); do
        # Any answer of the storage will do; a wrong certificate gives none.
        curl --silent --output /dev/null --max-time 10 "https://$name" && break
        if [ "$try" = 30 ]; then
            docker compose logs --tail 30 caddy
            die "https://$name does not answer yet. To return: deploy/domain.sh $old"
        fi
        sleep 5
    done
done
curl --silent --show-error --fail --output /dev/null "https://$new/healthz" || die "The site at https://$new is not healthy."
say "Done. The site is at https://$new"
