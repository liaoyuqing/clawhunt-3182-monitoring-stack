#!/usr/bin/env python3
"""AC4 evidence collector: delete a provisioned dashboard file, prove Grafana
drops it, then restore it with the documented git checkout + compose up flow."""
import argparse
import base64
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


def now():
    return datetime.now(timezone.utc).strftime("%H:%M:%S")


def request(url, password, method="GET"):
    token = base64.b64encode(("admin:" + password).encode()).decode()
    req = urllib.request.Request(url, method=method)
    req.add_header("Authorization", "Basic " + token)
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8", "replace")


def dashboard_state(url, password, uid):
    status, body = request(url + "/api/dashboards/uid/" + uid, password)
    if status != 200:
        return status, None
    payload = json.loads(body)
    return status, len(payload["dashboard"].get("panels", []))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=os.environ.get("GRAFANA_URL"))
    parser.add_argument("--password-file", default="secrets/grafana_admin_password")
    parser.add_argument("--dashboard", default="grafana/dashboards/redis.json")
    parser.add_argument("--uid", default="redis")
    parser.add_argument("--compose", default="docker-compose.monitoring.yml")
    parser.add_argument("--out", default="evidence/ac4_rollback.txt")
    args = parser.parse_args()
    if not args.url:
        parser.error("set GRAFANA_URL (or pass --url)")
    password = Path(args.password_file).read_text().strip()
    dashboard_path = Path(args.dashboard)
    lines = ["AC4 rollback drill started %s" % now()]

    status, panels = dashboard_state(args.url, password, args.uid)
    lines.append("[%s] before: GET /api/dashboards/uid/%s -> %d panels=%s file_exists=%s" % (now(), args.uid, status, panels, dashboard_path.exists()))
    if status != 200 or not dashboard_path.exists():
        lines.append("FAIL: precondition not met")
        Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines))
        return 1

    dashboard_path.unlink()
    lines.append("[%s] deleted %s from the provisioning bind mount" % (now(), dashboard_path.as_posix()))
    removed = False
    for _ in range(30):
        time.sleep(2)
        state, _panels = dashboard_state(args.url, password, args.uid)
        if state == 404:
            removed = True
            lines.append("[%s] after delete: API returns 404 (dashboard removed)" % now())
            break
    if not removed:
        lines.append("FAIL: dashboard still served after file deletion")

    lines.append("[%s] rollback: git checkout -- %s" % (now(), dashboard_path.as_posix()))
    checkout = subprocess.run(["git", "checkout", "--", dashboard_path.as_posix()], capture_output=True, text=True)
    lines.append("git checkout exit=%d %s" % (checkout.returncode, (checkout.stderr or "").strip()))
    lines.append("[%s] rollback: docker compose up -d" % now())
    compose = subprocess.run(["docker", "compose", "-f", args.compose, "up", "-d"], capture_output=True, text=True)
    lines.append("compose exit=%d" % compose.returncode)
    lines.append("file restored: %s" % dashboard_path.exists())

    restored = False
    restored_panels = None
    for _ in range(30):
        time.sleep(2)
        state, count = dashboard_state(args.url, password, args.uid)
        if state == 200:
            restored = True
            restored_panels = count
            lines.append("[%s] after rollback: API returns 200 panels=%d" % (now(), count))
            break
    ok = removed and restored and restored_panels == panels
    lines.append("uid=%s panels_before=%s panels_after=%s" % (args.uid, panels, restored_panels))
    lines.append("AC4 PASS" if ok else "AC4 FAIL")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
