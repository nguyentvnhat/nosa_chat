#!/usr/bin/env bash
# Roll the VPS back to the image and data from before the last release.sh.
#
# Usage: tools/nosa/rollback.sh
#
# Migrations only run forward, so the old image cannot run on the
# migrated database: this restores the database dump taken by release.sh
# right before the upgrade. Messages sent after that backup are lost.
set -euo pipefail

VPS="${NOSA_VPS:-kelpyadmin@184.168.122.14}"
REMOTE_DIR=/opt/zulip/docker-zulip

# Upload the script first so sudo and the confirmation read from the terminal.
ssh "$VPS" 'cat > /tmp/nosa-rollback.sh' <<'REMOTE'
set -euo pipefail
cd "$1"
OLD=$(cat /opt/zulip/backups/previous-image)
BACKUP=$(ls -1t /opt/zulip/backups/*.tar.gz | head -1)
echo "Roll back to $OLD using $BACKUP"
read -r -p "Messages sent since that backup will be lost. Type yes to continue: " ok
[ "$ok" = yes ] || exit 1

sed -i "s|^    image: \".*\"$|    image: \"$OLD\"|" compose.override.yaml
docker compose stop zulip
docker compose run --rm --no-deps -T -v /opt/zulip/backups:/backup zulip \
    tar xzf "/backup/$(basename "$BACKUP")" -C /data
DUMP=$(docker compose run --rm --no-deps -T --entrypoint sh zulip \
    -c 'ls -1t /data/backups/ | grep -m1 "^backup-"')
docker compose run --rm zulip app:restore "$DUMP"
docker compose up -d --wait zulip
echo "Rolled back to $OLD"
REMOTE
ssh -t "$VPS" "sudo bash /tmp/nosa-rollback.sh '$REMOTE_DIR'"
