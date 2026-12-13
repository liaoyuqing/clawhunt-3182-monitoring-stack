# Monitoring stack · Prometheus + Grafana + Alertmanager + exporters

A self-contained, code-provisioned monitoring stack for the member-space platform:
Prometheus (30-day retention), Grafana with three provisioned dashboards
(host / PostgreSQL / Redis), Alertmanager, `postgres_exporter`, `redis_exporter`,
`node_exporter` and cAdvisor. Every host port is published on the loopback
interface only; Grafana is meant to be reached through a bastion host or an
internal load balancer, never directly from the internet.

## Layout

| Path | Purpose |
| --- | --- |
| `docker-compose.monitoring.yml` | the whole stack |
| `prometheus/prometheus.yml` | scrape config template (`__SCRAPE_INTERVAL__`, `__ENVIRONMENT__`) |
| `prometheus/rules/monitoring.rules.yml` | alert rules shipped to Alertmanager |
| `prometheus/targets/*.json` | file service discovery, generated from the inventory |
| `inventory/dev/nodes.json` | fictional node inventory for the dev environment |
| `scripts/gen_targets.py` | generates `targets/*.json` from the inventory |
| `scripts/bootstrap.ps1` / `.sh` | generates local credentials, copies `.env.example` |
| `grafana/provisioning/` | datasource + dashboard providers |
| `grafana/dashboards/{host,pg,redis}.json` | dashboards provisioned into Grafana |
| `postgres/init/10-monitor.sh` | creates the read-only `monitor` role and `replicator` |
| `postgres/replica-entrypoint.sh` | standby bootstrap (`pg_basebackup -R`) |
| `tests/` | AC1–AC4 evidence collectors |
| `evidence/` | machine-readable logs and dashboard screenshots |

## Dependencies

- Docker Engine 24+ with Compose v2 (verified on Docker 29.10.1 / Compose v5.8.1).
- Python 3.9+ for `scripts/gen_targets.py` and the test scripts. Standard library only.
- No cloud account, no external SaaS: the stack runs entirely on one node for dev.

## Quick start

```bash
# 1. local credentials (git-ignored); production resolves the same secret names in KMS
powershell -ExecutionPolicy Bypass -File scripts/bootstrap.ps1   # Windows
./scripts/bootstrap.sh                                          # Linux

# 2. generate file-service-discovery targets from the node inventory
python scripts/gen_targets.py --inventory inventory/dev/nodes.json --out prometheus/targets

# 3. start everything
docker compose -f docker-compose.monitoring.yml up -d
docker compose -f docker-compose.monitoring.yml ps
```

Expected output of `ps`: eleven services in `running` state, `mon-postgres` and
`mon-redis` healthy, `mon-prometheus`, `mon-grafana`, `mon-alertmanager`,
`mon-node-exporter`, `mon-cadvisor`, `mon-postgres-exporter`, `mon-redis-exporter`,
the renderer, the standby and the two demo workload generators up.

Prometheus reaches its targets after one scrape interval (15 s by default):

```bash
python tests/ac1_datasource.py
# [ok] Host / CPU usage -> series=1
# ... three dashboards, every panel target returns data
# AC1 PASS: all panel targets returned data
```

## Variables

| Variable | Default | Meaning |
| --- | --- | --- |
| `MONITORING_RETENTION_DAYS` | `30` | Prometheus TSDB retention, rendered as `<n>d` |
| `SCRAPE_INTERVAL` | `15s` | global scrape interval, injected into the config template |
| `ENVIRONMENT` | `dev` | external label + dashboard environment selector |
| `GRAFANA_ADMIN_SECRET_NAME` | `clawhunt/monitoring/grafana-admin` | KMS entry that resolves to `secrets/grafana_admin_password` |
| `PG_MONITOR_SECRET_NAME` | `clawhunt/monitoring/pg-monitor` | KMS entry for the read-only exporter password |
| `PG_REPLICATION_SECRET_NAME` | `clawhunt/monitoring/pg-replication` | KMS entry for the standby role |
| `GRAFANA_ROOT_URL` | `http://monitoring.internal.example:3000` | public root URL used behind the internal load balancer |

`monitoring_retention_days`, `grafana_admin_secret_name` and `scrape_interval` are
the three knobs required by the work order; they map to the environment variables
above and no image rebuild is needed to change them.

## Credentials and the KMS integration point

The compose file consumes Docker secrets (`/run/secrets/*`):

- `grafana_admin_password` → `GF_SECURITY_ADMIN_PASSWORD__FILE`;
- `pg_superuser_password` → the PostgreSQL superuser;
- `pg_monitor_password` → the read-only `monitor` role used by `postgres_exporter`
  (`DATA_SOURCE_PASS_FILE`, never in the DSN);
- `pg_replication_password` → the `replicator` role.

For local development `scripts/bootstrap.*` generates random values and writes
`secrets/secret-sources.txt` with the mapping `local file <- KMS secret name`.
In production the same files are materialised by the deployment platform from
the credential service / KMS (Vault, cloud secret manager, or the customer's
credential service) before `docker compose up`; no credential is ever stored in
this repository, and `secrets/` plus `.env` are git-ignored.

## Dashboards

All three dashboards are provisioned from `grafana/dashboards/*.json` and start
with two selectors: **Environment** (from the `environment` external label) and
**Node** (multi-select, from the `node` target label).

- `host`: CPU usage, memory usage, disk usage, inode usage, network receive/
  transmit, load 1/5/15, container restarts and scrape-target health.
- `pg`: connections vs `max_connections`, TPS, slow statement count,
  replication lag, deadlocks, database size, top-10 tables by dead-tuple ratio
  (bloat proxy) and cache hit ratio.
- `redis`: memory usage vs `maxmemory`, keyspace hit rate, connected clients,
  evictions per second, total evictions, command rate and expired keys.

The PostgreSQL panels read from the `monitor` role only: `pg_monitor` plus
`pg_stat_statements`, no write privileges, no business account reuse.

## Verification

```bash
export GRAFANA_URL=<grafana base address>
export PROMETHEUS_URL=<prometheus base address>
python tests/ac1_datasource.py     # dashboards have live data
python tests/ac2_login.py          # anonymous -> login, no sign-up
python tests/ac3_ports.py          # loopback-only listeners, LAN probe fails
python tests/ac4_rollback.py       # delete a dashboard file, restore it
```

Set the two base addresses to the loopback endpoint of the published ports; the
scripts never hard-code credentials and read the Grafana password from
`secrets/grafana_admin_password`.

## Rollback (AC4)

Dashboard JSON lives in a bind mount (`grafana/dashboards`), outside the image,
and is versioned in git. To undo an accidental deletion or edit:

```bash
git checkout -- grafana/dashboards
docker compose -f docker-compose.monitoring.yml up -d
```

Grafana rescans the provisioning directory every 10 seconds and re-creates the
dashboard with the same uid and the same panels; no image rebuild is required.
The same flow rolls back the compose file itself: `git checkout --
docker-compose.monitoring.yml`, then `docker compose up -d`.

## Production notes

- On every application node run `node_exporter` and cAdvisor as host services
  (systemd), not containers, so the host mounts are real; in this dev compose
  they run as containers on the Docker Linux VM.
- Bind every published port to the node private address or the loopback
  interface. The compose file uses loopback; expose Grafana only through the
  bastion host / internal load balancer.
- Grafana has anonymous access and self-service sign-up disabled and the login
  form enabled. The admin password comes from the credential service.
- Alertmanager ships with a no-op receiver on purpose: wire the customer's IM /
  email gateway into `receivers` during rollout.
- The standby is a single streaming replica for lag visibility; promote it with
  `pg_ctl promote` only through the database runbook.

## Evidence

`evidence/` contains the raw output of the four acceptance checks, the
dashboard screenshots and the compose status captured on the dev host.
`evidence/ac1_queries.json` lists every rendered PromQL expression, the number
of returned series and a sample value, so the dashboards can be audited without
opening Grafana.
