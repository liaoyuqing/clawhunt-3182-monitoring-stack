#!/usr/bin/env python3
"""Render the three provisioned dashboards through Grafana's image renderer
service. The request authenticates as the admin user, so each PNG is the
server-side rendering of the dashboard with live data (not a mock)."""
import argparse
import base64
import os
import urllib.request
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=os.environ.get("GRAFANA_URL"))
    parser.add_argument("--password-file", default="secrets/grafana_admin_password")
    parser.add_argument("--out", default="evidence/shots")
    parser.add_argument("--width", default="1600")
    parser.add_argument("--height", default="900")
    parser.add_argument("--from", dest="time_from", default="now-1h")
    args = parser.parse_args()
    if not args.url:
        parser.error("set GRAFANA_URL (or pass --url)")
    password = Path(args.password_file).read_text().strip()
    token = base64.b64encode(("admin:" + password).encode()).decode()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for uid in ("host", "pg", "redis"):
        query = "/render/d/%s/_?orgId=1&kiosk&width=%s&height=%s&from=%s&to=now&var-environment=dev&var-node=All" % (
            uid, args.width, args.height, args.time_from)
        request = urllib.request.Request(args.url.rstrip("/") + query)
        request.add_header("Authorization", "Basic " + token)
        with urllib.request.urlopen(request, timeout=120) as response:
            payload = response.read()
            content_type = response.headers.get("Content-Type", "")
        target = out / (uid + ".png")
        target.write_bytes(payload)
        print("%s %d bytes %s" % (target.as_posix(), len(payload), content_type))
        if len(payload) < 10000 or "image" not in content_type:
            raise SystemExit("render failed for %s" % uid)


if __name__ == "__main__":
    main()
