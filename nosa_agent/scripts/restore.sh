#!/usr/bin/env bash
# Restores a backup made by backup.sh into an empty nosa_agent database.
#
# Usage:
#   nosa_agent/scripts/restore.sh <backup-file>
#
# Create the empty database first with create_db.sh.  Uses the same
# environment variables as backup.sh.
set -euo pipefail

backup="${1:?usage: restore.sh <backup-file>}"
db_name="${NOSA_AGENT_DB_NAME:-nosa_agent}"

PGPASSWORD="${NOSA_AGENT_DB_PASSWORD:?NOSA_AGENT_DB_PASSWORD must be set}" pg_restore \
    --host="${NOSA_AGENT_DB_HOST:-localhost}" --port="${NOSA_AGENT_DB_PORT:-5432}" \
    --username="${NOSA_AGENT_DB_USER:-nosa_agent}" \
    --no-owner --exit-on-error --single-transaction --dbname="$db_name" "$backup"

echo "Restored $backup into $db_name"
