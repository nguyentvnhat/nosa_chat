#!/usr/bin/env bash
# Back up the chat every night at 2:00 on a VPS installed by
# install-new.sh: dump the chat and agent databases, archive the /data
# volume and the secrets, and keep 7 daily and 4 weekly (Sunday) copies
# in /opt/zulip/backups/{daily,weekly}/<date>/.
# Release backups stay in /opt/zulip/backups for rollback.sh.
#
#   scp tools/nosa/backup.sh root@<ip>:/tmp/
#   ssh -t root@<ip> bash /tmp/backup.sh install
#
# "install" copies this script to /usr/local/sbin/nosa-backup.sh, adds the
# cron job and takes a first backup; rerun it to update the script.
# Without arguments, takes one backup now.
set -euo pipefail

DIR=/opt/zulip/backups
SCRIPT=/usr/local/sbin/nosa-backup.sh
LOG=/var/log/nosa-backup.log

if [ "${1:-}" = install ]; then
    if [ "$(id -u)" != 0 ]; then
        echo "Chạy bằng root." >&2
        exit 1
    fi
    install -m 755 "$0" "$SCRIPT"
    echo "0 2 * * * root $SCRIPT >>$LOG 2>&1" >/etc/cron.d/nosa-backup
    echo "Đã cài: sao lưu lúc 2:00 mỗi ngày, log ở $LOG. Sao lưu thử:"
    exec "$SCRIPT"
fi

STAMP=$(date +%F-%H%M)
mkdir -p "$DIR/daily" "$DIR/weekly"
cd /opt/zulip/docker-zulip

OUT=$DIR/daily/$STAMP
mkdir -p "$OUT"
chmod 700 "$OUT"

docker compose exec -T zulip /sbin/entrypoint.sh app:backup >/dev/null </dev/null
# Keep only the 2 newest database dumps inside /data so the archive doesn't grow.
docker compose exec -T zulip sh -c \
    'cd /data/backups && ls -1t | grep "^backup-" | tail -n +3 | xargs -r rm -rf' </dev/null
docker compose run --rm --no-deps -T -v "$OUT":/backup zulip \
    tar czf /backup/data.tar.gz -C /data . </dev/null
# The tasks of /viec/ live in the agent's own database.
docker compose run --rm --no-deps -T -u root -v "$OUT":/backup --entrypoint /app/scripts/backup.sh \
    nosa-viec /backup/nosa_agent.dump >/dev/null </dev/null
# agent.env holds NOSA_SECRET_KEY, without which the saved AI keys cannot be read.
tar czf "$OUT/config.tar.gz" -C / etc/nosa/agent.env opt/zulip/docker-zulip/.env \
    opt/zulip/docker-zulip/compose.override.yaml opt/zulip/docker-zulip/compose.nosa.yaml

if [ "$(date +%u)" = 7 ]; then
    cp -a "$OUT" "$DIR/weekly/"
fi
find "$DIR/daily" -mindepth 1 -maxdepth 1 -type d | sort -r | tail -n +8 | xargs -r rm -rf --
find "$DIR/weekly" -mindepth 1 -maxdepth 1 -type d | sort -r | tail -n +5 | xargs -r rm -rf --
echo "$(date '+%F %T') OK $STAMP $(du -sh "$OUT" | cut -f1)"
