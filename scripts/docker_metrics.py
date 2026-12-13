#!/usr/bin/env python3
"""Minimal Docker container metrics exporter, standard library only.

Reads the Docker Engine API over the mounted socket and exposes the restart
counter and start time per container. cAdvisor's image is hosted on a registry
that some isolated deployment hosts cannot reach; this sidecar provides the
container restart panel on those hosts and is scraped like any exporter.
"""
import argparse
import json
import os
import socket
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SOCKET_PATH = os.environ.get("DOCKER_SOCKET", "/var/run/docker.sock")
PROJECT_FILTER = os.environ.get("CONTAINER_FILTER_PROJECT", "")


def _decode_chunked(body):
    out = b""
    while body:
        line, _, rest = body.partition(b"\r\n")
        size = int(line.split(b";")[0] or b"0", 16)
        if size == 0:
            break
        out += rest[:size]
        body = rest[size + 2:]
    return out


def docker_get(path):
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(5)
    sock.connect(SOCKET_PATH)
    request = "GET %s HTTP/1.1\r\nHost: docker\r\nConnection: close\r\n\r\n" % path
    sock.sendall(request.encode("ascii"))
    chunks = []
    while True:
        data = sock.recv(65536)
        if not data:
            break
        chunks.append(data)
    sock.close()
    raw = b"".join(chunks)
    head, _, body = raw.partition(b"\r\n\r\n")
    if b"transfer-encoding: chunked" in head.lower():
        body = _decode_chunked(body)
    return json.loads(body.decode("utf-8"))


def escape(value):
    return str(value).replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def epoch(timestamp):
    if not timestamp or timestamp.startswith("0001-"):
        return 0.0
    parsed = timestamp.replace("Z", "+00:00")
    return datetime.fromisoformat(parsed).astimezone(timezone.utc).timestamp()


def collect():
    lines = []
    for item in docker_get("/containers/json?all=1"):
        detail = docker_get("/containers/%s/json" % item["Id"])
        labels = (detail.get("Config") or {}).get("Labels") or {}
        project = labels.get("com.docker.compose.project", "")
        if PROJECT_FILTER and project != PROJECT_FILTER:
            continue
        name = (item.get("Names") or ["/unknown"])[0].lstrip("/")
        state = detail.get("State") or {}
        base = 'name="%s",service="%s",project="%s",image="%s"' % (
            escape(name), escape(labels.get("com.docker.compose.service", "")),
            escape(labels.get("com.docker.compose.project", "")), escape(item.get("Image", "")))
        lines.append("container_restarts_total{%s} %d" % (base, int(detail.get("RestartCount", 0))))
        lines.append("container_start_time_seconds{%s} %.3f" % (base, epoch(state.get("StartedAt"))))
        lines.append("container_running{%s} %d" % (base, 1 if state.get("Running") else 0))
    return "\n".join(lines) + "\n"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/metrics"):
            try:
                payload = collect()
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; version=0.0.4")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload.encode("utf-8"))
            except Exception as error:  # keep the exporter up on transient API errors
                message = "docker_metrics_scrape_errors_total 1\n# %s\n" % error
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; version=0.0.4")
                self.end_headers()
                self.wfile.write(message.encode("utf-8"))
        elif self.path == "/healthz":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, fmt, *args):
        return


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--listen", default="0.0.0.0:9104")
    args = parser.parse_args()
    host, port = args.listen.rsplit(":", 1)
    server = ThreadingHTTPServer((host, int(port)), Handler)
    print("docker metrics exporter listening on %s:%s" % (host, port), flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
