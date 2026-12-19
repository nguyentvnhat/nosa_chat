#!/usr/bin/env bash
# Run an operation on one VPS from tools/nosa/vps.tsv, or on all of
# them, and record releases and rollbacks in docs/nosa/vps-log.md.
#
# Usage: tools/nosa/vps.sh <name|all> <command>
#   status           show the running image and containers
#   release [ref]    tools/nosa/release.sh (default ref: origin/main)
#   rollback         tools/nosa/rollback.sh
#   restart          restart all containers
#   logs             last 60 lines of the chat's log
set -euo pipefail
cd "$(dirname "$0")/../.."

TARGET=${1:?usage: vps.sh <name|all> <status|release|rollback|restart|logs>}
CMD=${2:?usage: vps.sh <name|all> <status|release|rollback|restart|logs>}
shift 2
LOG=docs/nosa/vps-log.md

remote() {
    ssh -t "$NOSA_VPS" "cd /opt/zulip/docker-zulip && sudo sh -c '$1'"
}

running_image() {
    ssh "$NOSA_VPS" "sed -n 's/^    image: \"\(.*\)\"\$/\1/p' /opt/zulip/docker-zulip/compose.override.yaml"
}

log() {
    printf '| %s | %s | %s | %s | %s |\n' "$(date '+%F %H:%M')" "$1" "$2" "$3" "$(git config user.name)" >>"$LOG"
}

run_one() {
    local name=$1
    export NOSA_VPS NOSA_SITE
    read -r NOSA_VPS NOSA_SITE < <(awk -v n="$name" '$1 == n {print $2, $3}' tools/nosa/vps.tsv) || true
    if [ -z "$NOSA_VPS" ]; then
        echo "Không có VPS '$name' trong tools/nosa/vps.tsv." >&2
        exit 1
    fi
    echo "===== $name ($NOSA_SITE)"
    case $CMD in
        status)
            echo "Image: $(running_image)"
            remote 'docker compose ps --format "table {{.Service}}\t{{.Image}}\t{{.Status}}"'
            ;;
        release)
            tools/nosa/release.sh "$@"
            log "$name" release "$(running_image)"
            ;;
        rollback)
            tools/nosa/rollback.sh
            log "$name" rollback "$(running_image)"
            ;;
        restart)
            remote 'docker compose restart'
            log "$name" restart "$(running_image)"
            ;;
        logs) remote 'docker compose logs --tail 60 zulip' ;;
        *)
            echo "Lệnh không hợp lệ: $CMD" >&2
            exit 1
            ;;
    esac
}

if [ "$TARGET" = all ]; then
    for name in $(awk '!/^#/ {print $1}' tools/nosa/vps.tsv); do
        run_one "$name" "$@"
    done
else
    run_one "$TARGET" "$@"
fi
