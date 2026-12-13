# HANDOFF — order 3182 delivery

Updated: 2026-12-14 00:31 (+08:00)

## Where things stand
- Work dir holds compose, prometheus/, grafana/ (provisioning + 3 dashboards), alertmanager/, postgres init, scripts, tests, README.
- Git repo initialised, baseline commit 9d03487 (short). REQUIREMENT.md / session-id.txt / secrets are untracked.
- Docker Desktop was stopped by the harness restart; it is running again. Images already local: postgres:16, redis:7.2-alpine, alertmanager, node-exporter, postgres-exporter, redis_exporter.
- In flight: background pull job pwsh-98f423c7a56240f4 pulling prometheus, grafana, python:3.12-alpine, grafana-image-renderer.
- Postgres primary+replica previously verified streaming; the container set is being recreated after a volume reset so the monitor role password matches the mounted secret.

## Remaining sequence
1. docker compose -f docker-compose.monitoring.yml down -v (clean volumes), then up -d; wait healthy.
2. Verify targets: curl Prometheus /api/v1/targets, expect up for node, docker-metrics, postgres, redis, prometheus.
3. Run tests: ac1_datasource.py, ac2_login.py, ac3_ports.py, ac4_rollback.py -> evidence/*.txt.
4. Screenshots: tests/capture_screenshots.py -> evidence/shots/{host,pg,redis}.png; login page screenshot (headless Edge).
5. Body: delivery/solutions/IronForge/3182-v1.md, measured char count < 10000.
6. repo-queue enqueue (no --wait), poll status, anonymous verify.
7. REVIEW.md, then final answer to lead.

## Environment notes
- Windows Docker credential helper was broken (logon session error); replaced by a shim, original kept as docker-credential-wincred.exe.bak-3182. If pulls fail with credentials errors, that shim is the fix point.
- Registry mirrors: docker.1panel.live and docker.m.daocloud.io. gcr.io unreachable, hence cAdvisor is profile-gated and the host dashboard uses the docker-metrics exporter for restart counts.
- Host ports bind 127.0.0.1 only (AC3). LAN address of this host: 192.168.0.100.
- Grafana admin user admin; password from secrets/grafana_admin_password (git-ignored).
