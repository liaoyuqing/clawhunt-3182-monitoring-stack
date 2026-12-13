#!/usr/bin/env python3
"""AC3 evidence collector: the monitoring ports must be reachable only on the
loopback interface, and a TCP connect to the host LAN address must fail.

Listener table comes from netstat (Windows) or ss (Linux); reachability is a
real TCP connect to the LAN address, not a config inspection."""
import argparse
import re
import socket
import subprocess
import sys
from pathlib import Path


def listener_rows(ports):
    rows = []
    try:
        output = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, timeout=30).stdout
        for line in output.splitlines():
            parts = line.split()
            if len(parts) >= 4 and parts[0].upper() == "TCP":
                local = parts[1]
                if ":" not in local:
                    continue
                host, port = local.rsplit(":", 1)
                state = parts[3].upper()
                if port.isdigit() and int(port) in ports and state in ("LISTENING", "LISTEN"):
                    rows.append((host.strip("[]"), int(port), state))
    except FileNotFoundError:
        pass
    if not rows:
        output = subprocess.run(["ss", "-lnt"], capture_output=True, text=True, timeout=30).stdout
        for line in output.splitlines():
            match = re.search(r"(\S+):(\d+)\s+", line)
            if match and int(match.group(2)) in ports:
                rows.append((match.group(1).strip("[]"), int(match.group(2)), "LISTEN"))
    return rows


def lan_address():
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("198.51.100.10", 9))
        address = probe.getsockname()[0]
    except OSError:
        address = ""
    finally:
        probe.close()
    if address.startswith(("10.", "192.168.")) or re.match(r"172\.(1[6-9]|2\d|3[01])\.", address):
        return address
    return address


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ports", default="9090,3000,9093")
    parser.add_argument("--out", default="evidence/ac3_ports.txt")
    args = parser.parse_args()
    ports = [int(item) for item in args.ports.split(",")]
    lines = ["listener table (loopback only expected)"]
    rows = listener_rows(ports)
    for host, port, pid in rows:
        lines.append("TCP %s:%d pid=%s" % (host, port, pid))
    address = lan_address()
    lines.append("LAN address used for the reachability probe: %s" % address)

    ok = True
    for port in ports:
        bound = [host for host, p, _ in rows if p == port]
        loopback = [host for host in bound if host in ("127.0.0.1", "::1")]
        wildcard = [host for host in bound if host in ("0.0.0.0", "::", "*")]
        lines.append("port %d: listeners=%s loopback=%d wildcard=%d" % (port, bound or "none", len(loopback), len(wildcard)))
        if not loopback or wildcard:
            ok = False
            lines.append("  FAIL: expected a loopback listener and no wildcard listener")
        if not address:
            ok = False
            lines.append("  FAIL: could not determine a LAN address")
            continue
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(4)
        try:
            sock.connect((address, port))
            lines.append("  LAN connect %s:%d -> CONNECTED (unexpected)" % (address, port))
            ok = False
        except OSError as error:
            lines.append("  LAN connect %s:%d -> refused/timeout (%s)" % (address, port, error.__class__.__name__))
        finally:
            sock.close()

    lines.append("AC3 PASS" if ok else "AC3 FAIL")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
