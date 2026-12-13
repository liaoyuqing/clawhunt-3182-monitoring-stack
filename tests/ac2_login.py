#!/usr/bin/env python3
"""AC2 evidence collector: anonymous access redirects to /login and the
login page offers no self-service registration."""
import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=os.environ.get("GRAFANA_URL"))
    parser.add_argument("--out", default="evidence/ac2_login.txt")
    parser.add_argument("--password-file", default="secrets/grafana_admin_password")
    args = parser.parse_args()
    if not args.url:
        parser.error("set GRAFANA_URL (or pass --url)")
    opener = urllib.request.build_opener(NoRedirect)
    lines = []
    ok = True

    req = urllib.request.Request(args.url + "/")
    try:
        response = opener.open(req, timeout=15)
        status, headers, body = response.status, response.headers, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        status, headers, body = error.code, error.headers, error.read().decode("utf-8", "replace")
    location = headers.get("Location", "")
    lines.append("GET / -> %d Location: %s" % (status, location))
    if status not in (301, 302, 303, 307, 308) or "/login" not in location:
        ok = False
        lines.append("FAIL: anonymous request was not redirected to /login")

    login_html = ""
    with urllib.request.urlopen(args.url + "/login", timeout=15) as response:
        login_html = response.read().decode("utf-8", "replace")
    signup_count = login_html.count('href="/signup"') + login_html.count('data-testid="signup-button"')
    lines.append("GET /login -> signup links: %d" % signup_count)
    if signup_count != 0:
        ok = False
        lines.append("FAIL: login page exposes a registration entry point")

    # Grafana 11 exposes the operator settings document at /api/admin/settings;
    # the legacy /api/settings path returns 404. Anonymous clients are rejected
    # even before the frontend settings document.
    password = Path(args.password_file).read_text().strip()
    token = base64.b64encode(("admin:" + password).encode()).decode()

    def fetch(path, auth):
        request = urllib.request.Request(args.url + path)
        if auth:
            request.add_header("Authorization", "Basic " + token)
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return response.status, response.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode("utf-8", "replace")

    legacy_status, _ = fetch("/api/settings", True)
    lines.append("GET /api/settings (admin) -> %d (Grafana 11 serves operator settings at /api/admin/settings)" % legacy_status)
    anon_status, _ = fetch("/api/frontend/settings", False)
    lines.append("GET /api/frontend/settings (anonymous) -> %d (settings not readable without login)" % anon_status)
    if anon_status != 401:
        ok = False
        lines.append("FAIL: anonymous request could read frontend settings")

    settings_status, settings_body = fetch("/api/admin/settings", True)
    settings = json.loads(settings_body) if settings_status == 200 else {}
    allow_signup = (settings.get("users") or {}).get("allow_sign_up")
    anonymous = (settings.get("auth.anonymous") or {}).get("enabled")
    lines.append("GET /api/admin/settings -> %d allow_sign_up=%r auth.anonymous.enabled=%r" % (settings_status, allow_signup, anonymous))
    if allow_signup != "false" or anonymous != "false":
        ok = False
        lines.append("FAIL: allow_sign_up or auth.anonymous.enabled is not false")
    lines.append("login page title token present: %s" % ("Grafana" in login_html))

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print("AC2 PASS" if ok else "AC2 FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
