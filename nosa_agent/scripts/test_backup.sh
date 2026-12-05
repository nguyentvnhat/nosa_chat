#!/usr/bin/env bash
# Acceptance test for backup.sh and restore.sh (AT-E1-21).
#
# Fills a scratch database with sample data, backs it up, restores the
# backup into a second, empty database and compares every table.
set -euo pipefail

cd "$(dirname "$0")/.."
unset VIRTUAL_ENV
read -r -a psql <<<"${PSQL:-sudo -u postgres psql}"

password="test-$RANDOM"
source_db=nosa_agent_backup_src
target_db=nosa_agent_backup_dst
workdir=$(mktemp -d)

cleanup() {
    rm -rf "$workdir"
    "${psql[@]}" -q -c "DROP DATABASE IF EXISTS $source_db" \
        -c "DROP DATABASE IF EXISTS $target_db" \
        -c "DROP ROLE IF EXISTS $source_db" -c "DROP ROLE IF EXISTS $target_db" >/dev/null 2>&1
}
trap cleanup EXIT
cleanup
mkdir -p "$workdir"

for db in "$source_db" "$target_db"; do
    NOSA_AGENT_DB_NAME=$db NOSA_AGENT_DB_USER=$db NOSA_AGENT_DB_PASSWORD=$password \
        scripts/create_db.sh >/dev/null
done

export NOSA_AGENT_DB_NAME=$source_db NOSA_AGENT_DB_USER=$source_db NOSA_AGENT_DB_PASSWORD=$password
uv run python - <<'PYTHON'
import os
from datetime import datetime, timezone

from sqlalchemy import URL

from nosa_agent.domain import TaskService
from nosa_agent.store import db
from nosa_agent.store.settings import set_setting


class Everyone:
    def can_view_stream(self, user_id: int, stream_id: int) -> bool:
        return True

    def is_moderator(self, user_id: int) -> bool:
        return True


name = os.environ["NOSA_AGENT_DB_NAME"]
url = URL.create(
    "postgresql+psycopg",
    username=name,
    password=os.environ["NOSA_AGENT_DB_PASSWORD"],
    host="localhost",
    database=name,
)
db.upgrade(url)
engine = db.make_engine(url)
with engine.begin() as connection:
    service = TaskService(connection, Everyone())
    board = service.get_or_create_stream_board(1, 10, "Kinh doanh")
    for index in range(5):
        task, _ = service.create_task(
            1,
            board_id=board,
            title=f"Việc thử {index} – có dấu",
            home_stream_id=10,
            assignee_zulip_id=2,
            due_at=datetime(2026, 12, 10 + index, 10, tzinfo=timezone.utc),
        )
    service.complete_task(2, task.id, expected_version=1)
set_setting(engine, "listener.last_message_id", 1234)
PYTHON

scripts/backup.sh "$workdir/backup.dump" >/dev/null
NOSA_AGENT_DB_NAME=$target_db NOSA_AGENT_DB_USER=$target_db scripts/restore.sh "$workdir/backup.dump" >/dev/null

dump_tables() {
    local db=$1
    for table in alembic_version agent_settings boards board_columns tasks task_events; do
        echo "== $table"
        PGPASSWORD=$password psql -h localhost -U "$db" -d "$db" -tA \
            -c "SELECT row_to_json(t)::text FROM $table t ORDER BY 1"
    done
}
dump_tables "$source_db" >"$workdir/source.txt"
dump_tables "$target_db" >"$workdir/target.txt"

rows=$(grep -vc "^==" "$workdir/source.txt")
if ! diff -u "$workdir/source.txt" "$workdir/target.txt"; then
    echo "FAIL: restored data differs" >&2
    exit 1
fi
[ "$rows" -ge 15 ] || { echo "FAIL: expected sample data, got $rows rows" >&2; exit 1; }
echo "PASS: $rows rows identical after backup and restore"
