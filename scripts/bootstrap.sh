#!/bin/bash
# POSIX counterpart of bootstrap.ps1 for Linux deployment nodes.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SECRET_DIR="$ROOT/secrets"
mkdir -p "$SECRET_DIR"

gen() {
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -base64 48 | tr -dc 'A-Za-z2-9' | head -c 32
  else
    tr -dc 'A-Za-z2-9' </dev/urandom | head -c 32
  fi
}

sources=""
for name in grafana_admin_password pg_superuser_password pg_monitor_password pg_replication_password; do
  path="$SECRET_DIR/$name"
  if [ ! -s "$path" ]; then gen > "$path"; fi
  resources="./secrets/$name"
  sources="$sources$resources"$'\n'
done
printf '%s' "$sources" > "$SECRET_DIR/secret-sources.txt"
[ -f "$ROOT/.env" ] || cp "$ROOT/.env.example" "$ROOT/.env"
echo "secrets ready in $SECRET_DIR"
