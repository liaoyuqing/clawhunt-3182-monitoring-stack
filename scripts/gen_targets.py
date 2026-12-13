#!/usr/bin/env python3
"""Generate Prometheus file_sd target files from a node inventory.

The inventory is JSON so the script has zero third-party dependencies:
  {"environment": "dev", "nodes": [{"name": ..., "role": ..., ...}]}

Roles:
  application -> app.json (node_exporter) and cadvisor.json (cAdvisor)
  database    -> db.json (postgres_exporter)
  cache       -> redis.json (redis_exporter)
"""
import argparse
import json
from pathlib import Path

GROUPS = {
    "app": ("application", "node_exporter"),
    "cadvisor": ("application", "cadvisor"),
    "docker": ("application", "docker_metrics"),
    "db": ("database", "postgres_exporter"),
    "redis": ("cache", "redis_exporter"),
}


def build(inventory):
    environment = inventory.get("environment", "dev")
    nodes = inventory.get("nodes", [])
    if not nodes:
        raise SystemExit("inventory contains no nodes")
    seen = set()
    for node in nodes:
        name = node.get("name")
        if not name or name in seen:
            raise SystemExit("node name missing or duplicated: %r" % name)
        seen.add(name)

    files = {key: [] for key in GROUPS}
    for node in nodes:
        role = node.get("role")
        for key, (wanted_role, address_key) in GROUPS.items():
            if role != wanted_role:
                continue
            address = node.get(address_key)
            if not address:
                raise SystemExit("node %s is missing %s" % (node["name"], address_key))
            files[key].append({
                "targets": [address],
                "labels": {"node": node["name"], "role": role, "environment": environment},
            })

    summary = []
    for key, entries in files.items():
        summary.append("%s.json: %d target(s)" % (key, len(entries)))
    return files, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", default="inventory/dev/nodes.json")
    parser.add_argument("--out", default="prometheus/targets")
    args = parser.parse_args()

    inventory = json.loads(Path(args.inventory).read_text(encoding="utf-8"))
    files, summary = build(inventory)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for key, entries in files.items():
        target = out / (key + ".json")
        target.write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8")
        print(summary[[k for k in files].index(key)])


if __name__ == "__main__":
    main()
