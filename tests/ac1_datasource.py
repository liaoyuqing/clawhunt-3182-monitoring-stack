#!/usr/bin/env python3
"""AC1 evidence collector.

Runs every panel target of the three provisioned dashboards against the
Prometheus HTTP API and records, per target: the rendered expression, the
number of returned series and a sample value. Exits non-zero when a target
errors or returns no series.
"""
import argparse
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DASHBOARDS = [("host", "host", "Host"), ("postgres", "pg", "PostgreSQL"), ("redis", "redis", "Redis")]


def render(expr, environment):
    expr = expr.replace("$__rate_interval", "1m").replace("$__range", "1h")
    expr = expr.replace("${environment}", environment).replace("$environment", environment)
    expr = expr.replace("${node}", ".*").replace("$node", ".*")
    return expr


def api(prometheus, path):
    url = prometheus.rstrip("/") + path
    with urllib.request.urlopen(url, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def query(prometheus, expr):
    params = urllib.parse.urlencode({"query": expr})
    payload = api(prometheus, "/api/v1/query?" + params)
    if payload.get("status") != "success":
        return {"error": payload.get("error", "unknown error"), "results": []}
    return {"error": None, "results": payload["data"]["result"]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prometheus", default=os.environ.get("PROMETHEUS_URL"))
    parser.add_argument("--dashboards", default="grafana/dashboards")
    parser.add_argument("--environment", default="dev")
    parser.add_argument("--out", default="evidence/ac1_queries.json")
    args = parser.parse_args()
    if not args.prometheus:
        parser.error("set PROMETHEUS_URL (or pass --prometheus)")

    failures = []
    report = {"generated_at": datetime.now(timezone.utc).isoformat(), "prometheus": args.prometheus, "dashboards": []}
    for filename, uid, label in DASHBOARDS:
        path = Path(args.dashboards) / (filename + ".json")
        dashboard = json.loads(path.read_text(encoding="utf-8"))
        entry = {"uid": uid, "title": dashboard["title"], "panels": []}
        total_series = 0
        for panel in dashboard["panels"]:
            for target in panel.get("targets", []):
                expr = render(target["expr"], args.environment)
                result = query(args.prometheus, expr)
                series = result["results"]
                total_series += len(series)
                sample = None
                if series:
                    first = series[0]
                    sample = {"metric": first.get("metric", {}), "value": first.get("value", [None, None])[1]}
                record = {
                    "panel": panel["title"],
                    "expr": expr,
                    "error": result["error"],
                    "series": len(series),
                    "sample": sample,
                }
                entry["panels"].append(record)
                status = "ok" if not result["error"] and series else "FAIL"
                print("[%s] %s / %s -> series=%d %s" % (status, label, panel["title"], len(series), result["error"] or ""))
                if result["error"] or not series:
                    failures.append("%s/%s: %s" % (uid, panel["title"], result["error"] or "no series"))
        entry["series_total"] = total_series
        report["dashboards"].append(entry)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("wrote %s" % out)
    if failures:
        print("AC1 FAIL: %d target(s) without data" % len(failures), file=sys.stderr)
        return 1
    print("AC1 PASS: all panel targets returned data")
    return 0


if __name__ == "__main__":
    sys.exit(main())
