#!/usr/bin/env python3
"""
graylog_search.py — Query Graylog API for host logs from the last X minutes.

Python stdlib only. No external dependencies.

Supports credential sources (in priority order):
  1. CLI arguments: --token / --username + --password
  2. Environment variables: GL_TOKEN / GL_USERNAME + GL_PASSWORD, GL_URL
  3. .env file (--env-file / auto-detect GRAYLOG_ENV_FILE / .env in CWD)
  4. Vaultwarden via vault-resolver (item "graylog")

Output formats: table (default), CSV (--csv), JSON (--json).

Usage:
  python3 graylog_search.py --host myserver --minutes 30
  python3 graylog_search.py --host myserver --minutes 60 --csv
  python3 graylog_search.py --token $GL_TOKEN -g https://graylog.example.com -H myserver -m 15 --json
  python3 graylog_search.py --host 10.0.0.50 --minutes 120 --app nginx --level error --limit 500

Author:  Rickk Barbosa
Version: 2.0.0 — Python stdlib edition
"""

import argparse
import base64
import csv
import json
import os
import re
import ssl
import sys
import subprocess
import shutil
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path
from io import StringIO

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DEFAULT_FIELDS = ["timestamp", "source", "application_name", "level", "message"]
ENV_VAR_MAP = {
    "token": "GL_TOKEN",
    "username": "GL_USERNAME",
    "password": "GL_PASSWORD",
    "url": "GL_URL",
}
ENV_FILE_HINTS = ["GRAYLOG_ENV_FILE", ".env", "graylog.env"]

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _parse_env_file(path: str) -> dict:
    """Parse a simple KEY=VALUE env file. Returns dict of found vars."""
    env = {}
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (FileNotFoundError, PermissionError, IsADirectoryError):
        return env
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r'^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$', line)
        if m:
            key, val = m.group(1), m.group(2)
            if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
                val = val[1:-1]
            env[key] = val
    return env


def _resolve_env_file(args_env_file: str | None) -> dict:
    """Try to load env from user-supplied path or auto-detect locations."""
    if args_env_file:
        return _parse_env_file(args_env_file)
    for hint in ENV_FILE_HINTS:
        path = os.environ.get(hint) or hint
        if path and Path(path).is_file():
            return _parse_env_file(str(path))
    return {}


def _resolve_vault(item: str = "graylog", field: str | None = None) -> str | None:
    """Try vault-resolver for on-demand credential resolution (optional)."""
    resolver = os.environ.get("VAULT_RESOLVER") or shutil.which("vault-resolver")
    if not resolver:
        return None
    try:
        req_id = f"{item}/{field}" if field else item
        proc = subprocess.run(
            [resolver, "resolve"],
            input=json.dumps({"ids": [req_id]}).encode(),
            capture_output=True,
            timeout=15,
        )
        if proc.returncode != 0:
            return None
        result = json.loads(proc.stdout.decode())
        return result.get("values", {}).get(item if not field else req_id)
    except Exception:
        return None


def _resolve_credentials(args) -> tuple[str, str, str | None, str | None]:
    """
    Resolve (url, token, username, password) from multiple sources.
    Priority: CLI args > env vars > .env file > vault.
    """
    env = _resolve_env_file(getattr(args, "env_file", None))
    os_env = os.environ

    # --- URL ---
    url = args.graylog_url
    if not url:
        url = os_env.get(ENV_VAR_MAP["url"]) or env.get(ENV_VAR_MAP["url"])
    if not url:
        url = _resolve_vault("graylog", "url")
    if not url:
        url = "http://localhost:9000"

    # --- Token (Token Auth) ---
    token = args.token
    if not token:
        token = os_env.get(ENV_VAR_MAP["token"]) or env.get(ENV_VAR_MAP["token"])
    if not token:
        token = _resolve_vault("graylog", "password")

    # --- Username + Password (Basic Auth) ---
    username = args.username or None
    password = args.password or None
    if not username:
        username = os_env.get(ENV_VAR_MAP["username"]) or env.get(ENV_VAR_MAP["username"])
    if not password:
        password = os_env.get(ENV_VAR_MAP["password"]) or env.get(ENV_VAR_MAP["password"])
    if not username or not password:
        if not username:
            vault_user = _resolve_vault("graylog", "username")
            if vault_user:
                username = vault_user
        if not password:
            vault_pass = _resolve_vault("graylog", "password")
            if vault_pass:
                password = vault_pass

    return url, token, username, password


# ---------------------------------------------------------------------------
# Core logic
# ---------------------------------------------------------------------------


def build_query(value: str) -> str:
    """Build Graylog query string — searches source OR message for the value."""
    v = value.replace('"', '\\"')
    return f'(source:"{v}" OR message:"{v}")'


def format_timestamp(ts: str) -> str:
    """Normalize ISO-8601 timestamp to YYYY-MM-DD HH:MM:SS."""
    try:
        cleaned = ts.replace("Z", "+00:00") if ts.endswith("Z") else ts
        dt = datetime.fromisoformat(cleaned)
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return ts


def _make_request(url: str, headers: dict, params: dict) -> dict:
    """HTTP GET with stdlib urllib, returns parsed JSON."""
    query_string = "&".join(f"{k}={urllib.request.quote(str(v))}" for k, v in params.items())
    full_url = f"{url}?{query_string}"

    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE

    req = urllib.request.Request(full_url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, context=ssl_ctx, timeout=30) as resp:
            body = resp.read().decode("utf-8")
            return json.loads(body)
    except urllib.error.HTTPError as e:
        print(f"Error {e.code} from Graylog API.", file=sys.stderr)
        try:
            detail = json.loads(e.read().decode("utf-8"))
            print("Details:", json.dumps(detail, indent=2), file=sys.stderr)
        except Exception:
            print("Response:", e.reason[:500] if e.reason else "", file=sys.stderr)
        sys.exit(1)
    except urllib.error.URLError as e:
        print(f"Connection error: {e.reason}", file=sys.stderr)
        sys.exit(1)


def _build_auth_header(auth) -> dict:
    """Build Authorization header from an auth tuple or token."""
    headers = {"Accept": "application/json", "X-Requested-By": "cli"}
    if auth:
        if isinstance(auth, tuple) and len(auth) == 2:
            # (token_value, "token") or (username, password)
            if auth[1] == "token":
                headers["Authorization"] = f"Basic {base64.b64encode(f'{auth[0]}:token'.encode()).decode()}"
            else:
                raw = base64.b64encode(f"{auth[0]}:{auth[1]}".encode()).decode()
                headers["Authorization"] = f"Basic {raw}"
    return headers


def fetch_logs(base_url: str, auth, query: str, minutes: int, limit: int) -> dict:
    """Call Graylog REST API /search/universal/relative."""
    url = f"{base_url.rstrip('/')}/api/search/universal/relative"
    params = {
        "query": query,
        "range": str(minutes * 60),
        "limit": str(limit),
    }
    headers = _build_auth_header(auth)
    return _make_request(url, headers, params)


def process_logs(data: dict, fields=None, app_filter=None, level_filter=None):
    """Extract rows from Graylog API response, applying optional filters."""
    if fields is None:
        fields = DEFAULT_FIELDS
    rows = []
    for item in data.get("messages", []):
        msg = item.get("message", {})
        if app_filter and msg.get("application_name") not in app_filter:
            continue
        if level_filter and str(msg.get("level")) not in level_filter:
            continue
        row = []
        for f in fields:
            val = msg.get(f, "")
            if f == "timestamp":
                val = format_timestamp(val)
            row.append(val)
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# Output formatters
# ---------------------------------------------------------------------------


def _column_widths(rows, headers):
    """Calculate max width per column."""
    widths = [len(h) for h in headers]
    for row in rows:
        for i, val in enumerate(row):
            widths[i] = max(widths[i], len(str(val)))
    return widths


def _table_row(values, widths):
    """Format a single table row with padding."""
    return "| " + " | ".join(str(v).ljust(w) for v, w in zip(values, widths)) + " |"


def _table_separator(widths):
    """Format a separator line."""
    return "+-" + "-+-".join("-" * w for w in widths) + "-+"


def print_table(rows, fields=None):
    """Print rows as a formatted table (stdlib-only)."""
    if fields is None:
        fields = DEFAULT_FIELDS
    if not rows:
        print("(no results)")
        return
    widths = _column_widths(rows, fields)
    sep = _table_separator(widths)
    print(sep)
    print(_table_row(fields, widths))
    print(sep)
    for row in rows:
        print(_table_row(row, widths))
    print(sep)


def format_table_string(rows, fields=None) -> str:
    """Return a string table (for programmatic use)."""
    buf = StringIO()
    stdout_orig = sys.stdout
    sys.stdout = buf
    try:
        print_table(rows, fields)
    finally:
        sys.stdout = stdout_orig
    return buf.getvalue()


def export_csv(rows, fields=None, csv_file=None):
    """Write rows in CSV format to file or stdout."""
    if fields is None:
        fields = DEFAULT_FIELDS
    if csv_file:
        with open(csv_file, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(fields)
            writer.writerows(rows)
        print(f"[+] Saved {len(rows)} results to {csv_file}")
    else:
        writer = csv.writer(sys.stdout)
        writer.writerow(fields)
        writer.writerows(rows)


def format_csv_string(rows, fields=None) -> str:
    """Return CSV string (for programmatic use)."""
    if fields is None:
        fields = DEFAULT_FIELDS
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(fields)
    writer.writerows(rows)
    return buf.getvalue()


def export_json(rows, fields=None, json_file=None):
    """Write rows as JSON array to file or stdout."""
    if fields is None:
        fields = DEFAULT_FIELDS
    data = [{fields[i]: row[i] for i in range(len(fields))} for row in rows]
    if json_file:
        with open(json_file, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
        print(f"[+] Saved {len(rows)} results to {json_file}")
    else:
        print(json.dumps(data, indent=2, ensure_ascii=False))


def format_json_string(rows, fields=None) -> str:
    """Return JSON string (for programmatic use)."""
    if fields is None:
        fields = DEFAULT_FIELDS
    data = [{fields[i]: row[i] for i in range(len(fields))} for row in rows]
    return json.dumps(data, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Query Graylog (last X minutes) by hostname or IP",
        epilog="Credentials resolved from: CLI args > env vars > .env file > Vaultwarden",
    )
    # Connection
    parser.add_argument("--graylog-url", "-g", default="",
                        help="Graylog URL (ex: https://graylog.example.com)")
    parser.add_argument("--env-file", default="",
                        help="Path to .env file with GL_* variables")

    # Auth (mutually exclusive: token OR username/password)
    auth_group = parser.add_mutually_exclusive_group()
    auth_group.add_argument("--token", "-t", default="",
                            help="Graylog Access Token")
    auth_group.add_argument("--username", default="",
                            help="Graylog username (Basic Auth)")

    parser.add_argument("--password", default="",
                        help="Graylog password (Basic Auth)")

    # Search
    parser.add_argument("--host", "-H", required=True,
                        help="IP or hostname to search")
    parser.add_argument("--minutes", "-m", type=int, required=True,
                        help="Last X minutes to search")
    parser.add_argument("--limit", "-l", type=int, default=200,
                        help="Max log entries (default: 200)")

    # Filters
    parser.add_argument("--app", default="",
                        help="Filter by application_name(s), comma-separated")
    parser.add_argument("--level", default="",
                        help="Filter by loglevel(s), comma-separated")

    # Output
    parser.add_argument("--csv", nargs="?", const=True,
                        help="CSV output: filename or print to stdout")
    parser.add_argument("--json", nargs="?", const=True,
                        help="JSON output: filename or print to stdout")

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    if args.username and not args.password:
        parser.error("--username requires --password")

    # Resolve credentials from all sources
    url, token, username, password = _resolve_credentials(args)

    if not url:
        parser.error(
            "No Graylog URL provided. Set GL_URL env var, "
            "add to .env file, or pass --graylog-url"
        )
    if not token and not (username and password):
        parser.error(
            "No credentials found. Provide --token, --username+--password, "
            "set GL_TOKEN/GL_USERNAME+GL_PASSWORD in env/.env, "
            "or add item 'graylog' in Vaultwarden"
        )

    # Build auth tuple: (value, type) where type is "token" or the password
    auth = (token, "token") if token else (username, password)

    # Build query and filters
    query = build_query(args.host)
    app_filter = args.app.split(",") if args.app else None
    level_filter = args.level.split(",") if args.level else None

    # Fetch and process
    data = fetch_logs(url, auth, query, args.minutes, args.limit)
    rows = process_logs(data, app_filter=app_filter, level_filter=level_filter)

    if not rows:
        print("No logs found with the given parameters.")
        sys.exit(0)

    # Output
    if args.csv:
        export_csv(rows, csv_file=args.csv if isinstance(args.csv, str) else None)
    elif args.json:
        export_json(rows, json_file=args.json if isinstance(args.json, str) else None)
    else:
        print_table(rows)


if __name__ == "__main__":
    main()
