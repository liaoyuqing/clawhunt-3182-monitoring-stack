# HANDOFF — order 3182

Updated 2026-12-14 06:54 (+08:00)

## Done
- Stack runs: 13 containers up (prometheus, grafana, alertmanager, renderer, postgres primary+replica, postgres/redis exporters, redis, node-exporter, docker-metrics, 2 load generators).
- evidence/stack.txt: compose ps, target health (5 up, cadvisor profile-gated down), sum(up)=5, replication streaming.
- evidence/ac1_queries.json: 27/27 dashboard targets returned data (AC1 PASS).
- evidence/ac2_login.txt: 302 to /login, signup=0, /api/admin/settings allow_sign_up=false anonymous=false, anonymous frontend settings 401 (AC2 PASS).
- evidence/ac3_ports.txt: 9090/3000/9093 loopback only, LAN connect refused (AC3 PASS).
- Images all local incl. grafana-image-renderer:3.11.6; renderer container up.

## Running
- AC4 rollback drill in background job.

## Remaining
1. Read AC4 output; ensure redis.json restored and git status clean.
2. Screenshots: python tests/capture_screenshots.py -> evidence/shots/{host,pg,redis}.png; login page via headless Edge.
3. Body delivery/solutions/IronForge/3182-v1.md (<10000 chars measured).
4. repo-queue enqueue (no --wait), poll, anonymous verify.
5. REVIEW.md + final answer.

## Ops
- If Docker Desktop is down after a harness restart: Start-Process 'C:\Program Files\Docker\Docker\Docker Desktop.exe' then poll docker version.
- Grafana admin password: secrets/grafana_admin_password (git-ignored).
- Do not commit REQUIREMENT.md/session-id.txt/HANDOFF/secrets.
