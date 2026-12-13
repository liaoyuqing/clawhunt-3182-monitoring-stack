#!/bin/bash
# Standby bootstrap: stream a base backup from the primary once, then start.
set -euo pipefail

export PGPASSWORD="$(cat /run/secrets/pg_replication_password)"
export PGDATA="${PGDATA:-/var/lib/postgresql/data/pgdata}"

if [ ! -s "$PGDATA/PG_VERSION" ]; then
  echo "[replica] waiting for primary"
  until pg_isready -h postgres -p 5432 -U replicator -d appdb >/dev/null 2>&1; do
    sleep 2
  done
  mkdir -p "$PGDATA"
  chown -R postgres:postgres "$(dirname "$PGDATA")"
  chmod 700 "$PGDATA"
  echo "[replica] pg_basebackup start"
  gosu postgres pg_basebackup -D "$PGDATA" -Fp -Xs -R -P \
    -d "host=postgres port=5432 user=replicator password=${PGPASSWORD}"
  echo "[replica] base backup done"
fi

exec docker-entrypoint.sh postgres
