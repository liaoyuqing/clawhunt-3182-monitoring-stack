#!/usr/bin/env python3
"""AC2 evidence collector: anonymous access redirects to /login and the
login page offers no self-service registration."""
import argparse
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

    with urllib.request.urlopen(args.url + "/api/settings", timeout=15) as response:
        settings = json.loads(response.read().decode("utf-8"))
    allow_signup = settings.get("allowSignUp")
    anonymous = settings.get("anonymousEnabled")
    if allow_signup is None and isinstance(settings.get("auth"), dict):
        allow_signup = settings["auth"].get("allowSignUp")
    if anonymous is None and isinstance(settings.get("auth"), dict):
        anonymous = settings["auth"].get("anonymous", {}).get("enabled")
    lines.append("GET /api/settings -> allowSignUp=%r anonymousEnabled=%r" % (allow_signup, anonymous))
    if allow_signup is not False or anonymous is not False:
        ok = False
        lines.append("FAIL: allowSignUp or anonymousEnabled is not false")
    lines.append("login page title token present: %s" % ("Grafana" in login_html))

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print("AC2 PASS" if ok else "AC2 FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
