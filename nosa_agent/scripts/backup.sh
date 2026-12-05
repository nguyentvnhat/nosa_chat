#!/usr/bin/env bash
# Backs up the nosa_agent database to a pg_dump custom-format file.
#
# Usage:
#   nosa_agent/scripts/backup.sh [output-file]
#
# Uses NOSA_AGENT_DB_NAME, NOSA_AGENT_DB_USER, NOSA_AGENT_DB_PASSWORD,
# NOSA_AGENT_DB_HOST and NOSA_AGENT_DB_PORT, as in nosa_agent/.env.
set -euo pipefail

db_name="${NOSA_AGENT_DB_NAME:-nosa_agent}"
output="${1:-nosa_agent-$(date +%Y%m%d-%H%M%S).dump}"

PGPASSWORD="${NOSA_AGENT_DB_PASSWORD:?NOSA_AGENT_DB_PASSWORD must be set}" pg_dump \
    --host="${NOSA_AGENT_DB_HOST:-localhost}" --port="${NOSA_AGENT_DB_PORT:-5432}" \
    --username="${NOSA_AGENT_DB_USER:-nosa_agent}" \
    --format=custom --no-owner --file="$output" "$db_name"

echo "Backed up $db_name to $output"
