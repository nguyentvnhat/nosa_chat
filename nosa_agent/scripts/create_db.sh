#!/usr/bin/env bash
# Creates the nosa_agent PostgreSQL database and role (ADR-002, G2).
#
# The role owns only its own database, cannot create databases or
# roles, and cannot connect to the Zulip database.  Safe to run
# repeatedly: existing objects are updated, not recreated.
#
# Usage:
#   NOSA_AGENT_DB_PASSWORD=... nosa_agent/scripts/create_db.sh
#
# Optional environment variables:
#   NOSA_AGENT_DB_NAME           (default: nosa_agent)
#   NOSA_AGENT_DB_USER           (default: nosa_agent)
#   NOSA_AGENT_DB_CONN_LIMIT     (default: 20)
#   ZULIP_DB_NAME                (default: zulip)
#   PSQL                         (default: sudo -u postgres psql)
set -euo pipefail

db_name="${NOSA_AGENT_DB_NAME:-nosa_agent}"
db_user="${NOSA_AGENT_DB_USER:-nosa_agent}"
conn_limit="${NOSA_AGENT_DB_CONN_LIMIT:-20}"
zulip_db="${ZULIP_DB_NAME:-zulip}"
read -r -a psql <<<"${PSQL:-sudo -u postgres psql}"

if [ -z "${NOSA_AGENT_DB_PASSWORD:-}" ]; then
    echo "error: NOSA_AGENT_DB_PASSWORD must be set" >&2
    exit 1
fi
if ! [[ "$db_name" =~ ^[a-z_][a-z0-9_]*$ && "$db_user" =~ ^[a-z_][a-z0-9_]*$ && "$zulip_db" =~ ^[a-z_][a-z0-9_]*$ ]]; then
    echo "error: database and user names must match [a-z_][a-z0-9_]*" >&2
    exit 1
fi
if ! [[ "$conn_limit" =~ ^[0-9]+$ ]]; then
    echo "error: NOSA_AGENT_DB_CONN_LIMIT must be a number" >&2
    exit 1
fi

# The password is passed on stdin rather than the command line, so it
# does not show up in the process list.
"${psql[@]}" -v ON_ERROR_STOP=1 -q \
    -v db_name="$db_name" -v db_user="$db_user" -v conn_limit="$conn_limit" \
    -v zulip_db="$zulip_db" <<EOF
\set db_password '$(printf '%s' "$NOSA_AGENT_DB_PASSWORD" | sed "s/'/''/g")'

SELECT format('CREATE ROLE %I LOGIN', :'db_user')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'db_user') \gexec

SELECT format(
    'ALTER ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS CONNECTION LIMIT %s PASSWORD %L',
    :'db_user', :'conn_limit', :'db_password'
) \gexec

SELECT format('CREATE DATABASE %I OWNER %I ENCODING %L TEMPLATE template0', :'db_name', :'db_user', 'UTF8')
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'db_name') \gexec

SELECT format('ALTER DATABASE %I OWNER TO %I', :'db_name', :'db_user') \gexec
SELECT format('ALTER DATABASE %I CONNECTION LIMIT %s', :'db_name', :'conn_limit') \gexec
SELECT format('REVOKE ALL ON DATABASE %I FROM PUBLIC', :'db_name') \gexec
SELECT format('GRANT CONNECT, TEMPORARY ON DATABASE %I TO %I', :'db_name', :'db_user') \gexec

-- PostgreSQL lets every role connect to every database and, before
-- version 15, create tables in its public schema.  Zulip connects as
-- the database owner, so it does not need these PUBLIC grants.
SELECT format('REVOKE CONNECT, TEMPORARY ON DATABASE %I FROM PUBLIC', :'zulip_db')
WHERE EXISTS (SELECT 1 FROM pg_database WHERE datname = :'zulip_db') \gexec
EOF

if "${psql[@]}" -tA -c "SELECT 1 FROM pg_database WHERE datname = '$zulip_db'" | grep -q 1; then
    "${psql[@]}" -v ON_ERROR_STOP=1 -q -d "$zulip_db" -c "REVOKE CREATE ON SCHEMA public FROM PUBLIC"
fi

echo "Database '$db_name' is ready for role '$db_user' (connection limit $conn_limit)."
