#!/bin/sh
# Read-only snapshot. Run from the repository root while the fault is present.
set -u
umask 077
{
    date -u '+UTC %Y-%m-%dT%H:%M:%SZ'
    echo '--- services ---'
    docker compose ps -a
    echo '--- container state / OOM / restarts ---'
    for service in storage web caddy; do
        for container in $(docker compose ps -aq "$service"); do
            docker inspect --format '{{.Name}} status={{.State.Status}} oom={{.State.OOMKilled}} restarts={{.RestartCount}} exit={{.State.ExitCode}}' "$container"
        done
    done
    echo '--- CPU / memory / network / block IO ---'
    containers=$(docker compose ps -q storage web caddy)
    if [ -n "$containers" ]; then docker stats --no-stream $containers; fi
    echo '--- host disk space ---'
    df -h
    echo '--- storage volume space ---'
    docker compose exec -T storage df -h /data
    echo '--- recent storage / proxy / web logs ---'
    docker compose logs --no-color --since 30m --tail 300 storage caddy web
} 2>&1 | sed -E 's/(X-Amz-[A-Za-z-]+)=([^& "[:space:]]+)/\1=[REDACTED]/g'
