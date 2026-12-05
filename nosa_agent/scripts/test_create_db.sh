#!/usr/bin/env bash
# Acceptance tests for create_db.sh (AT-E0-08, AT-E0-09).
#
# Runs create_db.sh twice against a scratch database name, checks that
# the role cannot read the Zulip database, then drops what it created.
#
# Usage (inside the development environment):
#   nosa_agent/scripts/test_create_db.sh
set -euo pipefail

cd "$(dirname "$0")"

export NOSA_AGENT_DB_NAME=nosa_agent_test
export NOSA_AGENT_DB_USER=nosa_agent_test
export NOSA_AGENT_DB_PASSWORD="test-$RANDOM-'quote"
zulip_db="${ZULIP_DB_NAME:-zulip}"
read -r -a psql <<<"${PSQL:-sudo -u postgres psql}"

cleanup() {
    "${psql[@]}" -q -c "REVOKE ALL ON DATABASE $zulip_db FROM $NOSA_AGENT_DB_USER" 2>/dev/null || true
    "${psql[@]}" -q -c "DROP DATABASE IF EXISTS $NOSA_AGENT_DB_NAME" \
        -c "DROP ROLE IF EXISTS $NOSA_AGENT_DB_USER" >/dev/null 2>&1
}
trap cleanup EXIT
cleanup

as_agent() {
    PGPASSWORD="$NOSA_AGENT_DB_PASSWORD" psql -h localhost -U "$NOSA_AGENT_DB_USER" \
        -v ON_ERROR_STOP=1 -tA "$@"
}

fail() {
    echo "FAIL: $1" >&2
    exit 1
}

echo "AT-E0-09: running create_db.sh twice"
./create_db.sh >/dev/null || fail "first run"
./create_db.sh >/dev/null || fail "second run"

echo "Role can use its own database"
as_agent -d "$NOSA_AGENT_DB_NAME" -c "CREATE TABLE t (id int); INSERT INTO t VALUES (1); DROP TABLE t;" \
    >/dev/null || fail "role cannot write to its own database"

echo "Role attributes and connection limit"
attrs=$("${psql[@]}" -tA -c "SELECT rolsuper, rolcreatedb, rolcreaterole, rolconnlimit FROM pg_roles WHERE rolname = '$NOSA_AGENT_DB_USER'")
[ "$attrs" = "f|f|f|20" ] || fail "unexpected role attributes: $attrs"

echo "Role cannot connect to '$zulip_db'"
if output=$(as_agent -d "$zulip_db" -c "SELECT 1" 2>&1); then
    fail "role can connect to $zulip_db"
fi
case "$output" in
    *"permission denied"*) ;;
    *) fail "unexpected error connecting to $zulip_db: $output" ;;
esac

echo "AT-E0-08: role cannot SELECT from any table in '$zulip_db'"
# Grant CONNECT temporarily so this checks table privileges, not just
# the database-level block above.
"${psql[@]}" -q -c "GRANT CONNECT ON DATABASE $zulip_db TO $NOSA_AGENT_DB_USER"
tables=$("${psql[@]}" -d "$zulip_db" -tA -c "SELECT quote_ident(schemaname) || '.' || quote_ident(tablename) FROM pg_tables WHERE schemaname NOT IN ('pg_catalog', 'information_schema')")
[ -n "$tables" ] || fail "no tables found in '$zulip_db'"
checked=0
while read -r table; do
    if output=$(as_agent -d "$zulip_db" -c "SELECT 1 FROM $table LIMIT 1" 2>&1); then
        fail "role can read $table"
    fi
    case "$output" in
        *"permission denied"*) ;;
        *) fail "unexpected error reading $table: $output" ;;
    esac
    checked=$((checked + 1))
done <<<"$tables"
"${psql[@]}" -q -c "REVOKE CONNECT ON DATABASE $zulip_db FROM $NOSA_AGENT_DB_USER"
echo "  permission denied on all $checked tables"

echo "Role cannot create tables in '$zulip_db'"
"${psql[@]}" -q -c "GRANT CONNECT ON DATABASE $zulip_db TO $NOSA_AGENT_DB_USER"
if as_agent -d "$zulip_db" -c "CREATE TABLE public.nosa_agent_probe (id int)" >/dev/null 2>&1; then
    "${psql[@]}" -q -d "$zulip_db" -c "DROP TABLE public.nosa_agent_probe"
    fail "role can create tables in $zulip_db"
fi
"${psql[@]}" -q -c "REVOKE CONNECT ON DATABASE $zulip_db FROM $NOSA_AGENT_DB_USER"

echo "PASS"
