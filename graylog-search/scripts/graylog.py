#!/usr/bin/env python3
"""
graylog.py — Hermes Agent wrapper for Graylog SIEM log queries.

This module resolves credentials via vault-resolver and provides a
programmatic API for querying Graylog logs, designed to be called
from Hermes tools, cron jobs, or interactive agent sessions.

Usage (CLI):
  python3 graylog.py logs --host lido-eth-validator03-mainnet --minutes 30
  python3 graylog.py logs --host 10.0.0.50 --minutes 120 --app nginx --level error --csv
  python3 graylog.py logs -H myserver -m 60 --limit 500 --json

Usage (Python):
  from scripts.graylog import GraylogClient
  client = GraylogClient()
  rows = client.search("myhost", minutes=30, limit=100)
  print(client.format_table(rows))
"""

import json
import os
import subprocess
import sys
from pathlib import Path

# Allow direct import of sibling graylog_search
SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from graylog_search import (
    fetch_logs,
    process_logs,
    DEFAULT_FIELDS,
    build_query,
    print_table,
    export_csv,
    export_json,
)
from requests.auth import HTTPBasicAuth


# ---------------------------------------------------------------------------
# Vault / credential resolution (Hermes-specific)
# ---------------------------------------------------------------------------

VAULT_RESOLVER = os.environ.get("VAULT_RESOLVER") or \
    __import__("shutil").which("vault-resolver") or "vault-resolver"


def _resolve_vault(item: str, field: str | None = None) -> str | None:
    """Resolve a single credential from Vaultwarden via vault-resolver."""
    req_id = f"{item}/{field}" if field else item
    try:
        proc = subprocess.run(
            [VAULT_RESOLVER, "resolve"],
            input=json.dumps({"ids": [req_id]}).encode(),
            capture_output=True, timeout=15,
        )
        if proc.returncode != 0:
            return None
        result = json.loads(proc.stdout.decode())
        return result.get("values", {}).get(item if not field else req_id)
    except Exception:
        return None


def _resolve_env_file(path: str | None = None) -> dict:
    """Load env vars from a .env file (KEY=VALUE format)."""
    import re
    candidates = []
    if path:
        candidates.append(path)
    candidates.extend([
        os.environ.get("GRAYLOG_ENV_FILE", ""),
        ".env",
        "graylog.env",
    ])
    env = {}
    for c in candidates:
        if not c:
            continue
        try:
            text = Path(c).read_text(encoding="utf-8")
        except (FileNotFoundError, PermissionError):
            continue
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
        if env:
            break
    return env


# ---------------------------------------------------------------------------
# GraylogClient — main API
# ---------------------------------------------------------------------------


class GraylogClient:
    """
    Hermes-friendly Graylog client.

    Resolves credentials from vault-resolver first, then falls back
    to env vars (.env file), then env file auto-detect.

    Args:
        vault_item: Vaultwarden item name (default: "graylog")
        env_file: Optional explicit .env file path
    """

    def __init__(self, vault_item: str = "graylog", env_file: str | None = None):
        self.vault_item = vault_item
        self._url: str | None = None
        self._auth = None
        self._resolved_from = "none"

        # Attempt resolution
        self._resolve(env_file)

    def _resolve(self, env_file: str | None):
        """Resolve URL + auth from vault → env vars → .env, in that order."""
        vault_url = _resolve_vault(self.vault_item, "url")
        vault_token = _resolve_vault(self.vault_item, "password")
        vault_username = _resolve_vault(self.vault_item, "username")
        vault_password = _resolve_vault(self.vault_item, "password")

        env_url = os.environ.get("GL_URL") or ""
        env_token = os.environ.get("GL_TOKEN") or ""

        dotenv = _resolve_env_file(env_file)
        dotenv_url = dotenv.get("GL_URL", "")
        dotenv_token = dotenv.get("GL_TOKEN", "")

        # Helper to pick first non-empty URL
        def _pick_url():
            return (vault_url or env_url or dotenv_url).rstrip("/")

        def _pick_token():
            return vault_token or env_token or dotenv_token

        # 1. Vaultwarden token (+ URL from anywhere)
        url = _pick_url()
        token = _pick_token()
        if url and token:
            self._url = url
            self._auth = HTTPBasicAuth(token, "token")
            self._resolved_from = (
                "vaultwarden" if vault_token else
                "env" if env_token else
                "env_file"
            )
            return

        # 2. Basic Auth from vault (username + password)
        url = vault_url or env_url or dotenv_url
        if url and vault_username and vault_password:
            self._url = url
            self._auth = HTTPBasicAuth(vault_username, vault_password)
            self._resolved_from = "vaultwarden-basic"
            return

        raise RuntimeError(
            "Graylog credentials not found. "
            "Add item 'graylog' in Vaultwarden (with password + url field), "
            "set GL_URL + GL_TOKEN in env, or provide a .env file."
        )

    @property
    def url(self) -> str:
        return self._url or ""

    @property
    def auth_source(self) -> str:
        return self._resolved_from

    def search(
        self,
        host: str,
        minutes: int = 30,
        limit: int = 200,
        app_filter: list[str] | None = None,
        level_filter: list[str] | None = None,
    ) -> list[list]:
        """
        Search Graylog for logs matching a host/IP.

        Args:
            host: Hostname or IP to search.
            minutes: Look-back window in minutes.
            limit: Max log entries.
            app_filter: Optional list of application_names to include.
            level_filter: Optional list of log levels to include.

        Returns:
            List of rows, where each row is [timestamp, source, app, level, message].
        """
        query = build_query(host)
        data = fetch_logs(self._url, self._auth, query, minutes, limit)
        return process_logs(data, app_filter=app_filter, level_filter=level_filter)

    def format_table(self, rows: list[list]) -> str:
        """Return a string table of the results."""
        from io import StringIO
        buf = StringIO()
        stdout_orig = sys.stdout
        sys.stdout = buf
        try:
            print_table(rows)
        finally:
            sys.stdout = stdout_orig
        return buf.getvalue()

    def format_csv(self, rows: list[list]) -> str:
        """Return CSV string of the results."""
        from io import StringIO
        buf = StringIO()
        stdout_orig = sys.stdout
        sys.stdout = buf
        try:
            export_csv(rows)
        finally:
            sys.stdout = stdout_orig
        return buf.getvalue()

    def format_json(self, rows: list[list]) -> str:
        """Return JSON string of the results."""
        data = [{DEFAULT_FIELDS[i]: row[i] for i in range(len(DEFAULT_FIELDS))} for row in rows]
        return json.dumps(data, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# CLI entry point (delegates to graylog_search style args)
# ---------------------------------------------------------------------------


def cli():
    """CLI entry point. Uses the same arguments as graylog_search.py."""
    from graylog_search import build_parser
    parser = build_parser()
    args = parser.parse_args()

    try:
        client = GraylogClient(env_file=args.env_file or None)
    except RuntimeError as e:
        print(f"[!] {e}", file=sys.stderr)
        sys.exit(1)

    app_filter = args.app.split(",") if args.app else None
    level_filter = args.level.split(",") if args.level else None

    rows = client.search(
        host=args.host,
        minutes=args.minutes,
        limit=args.limit,
        app_filter=app_filter,
        level_filter=level_filter,
    )

    if not rows:
        print("No logs found with the given parameters.")
        sys.exit(0)

    if args.csv:
        print(client.format_csv(rows) if not isinstance(args.csv, str) else "")
        if isinstance(args.csv, str):
            with open(args.csv, "w", newline="", encoding="utf-8") as f:
                f.write(client.format_csv(rows))
            print(f"[+] Saved {len(rows)} results to {args.csv}")
    elif args.json:
        output = client.format_json(rows)
        if isinstance(args.json, str):
            with open(args.json, "w", encoding="utf-8") as f:
                f.write(output)
            print(f"[+] Saved {len(rows)} results to {args.json}")
        else:
            print(output)
    else:
        print(client.format_table(rows))


if __name__ == "__main__":
    cli()
