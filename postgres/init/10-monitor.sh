#!/bin/bash
# Creates the read-only monitoring role used by postgres_exporter and the
# streaming replication role used by the standby. Passwords come from the
# credential files mounted under /run/secrets (KMS/credential-service point).
set -euo pipefail

MONITOR_PW="$(cat /run/secrets/pg_monitor_password)"
REPL_PW="$(cat /run/secrets/pg_replication_password)"

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<SQL
CREATE ROLE monitor LOGIN PASSWORD '${MONITOR_PW}';
GRANT pg_monitor TO monitor;
GRANT CONNECT ON DATABASE ${POSTGRES_DB} TO monitor;
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;
CREATE ROLE replicator WITH REPLICATION LOGIN PASSWORD '${REPL_PW}';
SQL

echo "host replication replicator 0.0.0.0/0 scram-sha-256" >> "$PGDATA/pg_hba.conf"
echo "[init] monitor + replicator roles created"
