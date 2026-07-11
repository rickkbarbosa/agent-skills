---
name: graylog-search
description: "Query Graylog SIEM for host logs by hostname or IP, with flexible credential sources and multiple output formats (table/CSV/JSON). Use when you need to investigate recent log activity on any monitored host."
version: 1.0.0
author: Rickk Barbosa
license: MIT
platforms: [linux, darwin]
metadata:
  hermes:
    tags:
      - graylog
      - siem
      - logs
      - observability
      - devops
      - security
    category: devops
    related_skills: []
    requires_toolsets: [terminal]
  openclaw:
    os: [linux, darwin]
    requires:
      bins: [python3, pip]
    install:
      pip: "requests"
required_environment_variables:
  - name: GL_URL
    prompt: "Graylog server URL"
    help: "Base URL of your Graylog instance (e.g. https://graylog.example.com)"
    required_for: "Graylog API access"
  - name: GL_TOKEN
    prompt: "Graylog Access Token"
    help: "Create at: Graylog UI > System > Users > your-user > Tokens"
    required_for: "Graylog API authentication"
---

# Graylog Search

Query Graylog logs by hostname or IP for the last N minutes. Supports
multiple credential sources (CLI flags / env vars / `.env` file / Vaultwarden),
output formats (table / CSV / JSON), and optional filters (application_name,
loglevel).

## When to use this skill

- A host is showing anomalous behaviour and you need recent logs
- An alert fired and you want to correlate with log activity
- You want to export log data for offline analysis
- You need to verify that a service is logging correctly

## Scope

### Included in this version

- Search by hostname or IP (searches `source` and `message` fields)
- Configurable time window (last N minutes)
- Output: pretty table (default), CSV, or JSON
- Filters: `application_name`, `loglevel`
- Credential sources: CLI args, env vars, `.env` file, Vaultwarden (optional)
- Hermes Agent integration via `GraylogClient` class

### Not included

- Real-time streaming / tailing
- Cross-host aggregation or dashboard rendering
- Graylog configuration management (index sets, streams, dashboards)

## Structure

```
graylog-search/
├── SKILL.md                     ← This file (skill specification)
├── .env.example                 ← Template for local credential setup
├── scripts/
│   ├── graylog_search.py        ← Standalone CLI (zero Hermes dependency)
│   └── graylog.py               ← Hermes wrapper with programmatic API
└── references/
    └── guide.md                 ← Extended usage guide and examples
```

## Quick Start

### 1. Install dependencies

```bash
pip install requests
# Optional: prettier tables
pip install tabulate
```

### 2. Setup credentials

**Option A — CLI arguments (quickest):**

```bash
python3 scripts/graylog_search.py \
    --host myserver \
    --minutes 30 \
    --graylog-url https://graylog.example.com \
    --token "your-access-token"
```

**Option B — Environment variables:**

```bash
export GL_URL="https://graylog.example.com"
export GL_TOKEN="your-access-token"
python3 scripts/graylog_search.py --host myserver --minutes 30
```

**Option C — `.env` file:**

```bash
cp .env.example graylog.env
# Edit graylog.env with your GL_URL and GL_TOKEN
python3 scripts/graylog_search.py --host myserver --minutes 30
```

### 3. Run a search

```bash
# Basic — last 30 minutes
python3 scripts/graylog_search.py --host myserver --minutes 30

# With filters and CSV output
python3 scripts/graylog_search.py \
    --host myserver \
    --minutes 120 \
    --level error \
    --app nginx \
    --csv logs.csv

# JSON output
python3 scripts/graylog_search.py \
    --host myserver \
    --minutes 60 \
    --json
```

## Credential Resolution Order

Both scripts resolve credentials in this priority (first match wins):

1. **CLI flags** — `--token`, `--username`+`--password`, `--graylog-url`
2. **Environment variables** — `GL_TOKEN`, `GL_URL`, `GL_USERNAME`, `GL_PASSWORD`
3. **`.env` file** — auto-detected: `GRAYLOG_ENV_FILE` → `.env` → `graylog.env`
4. **Vaultwarden** — optional, requires `vault-resolver` CLI (Hermes ecosystem).
   Item `graylog` with:
   - `login.password` → resolved as `graylog/password` (Access Token)
   - custom field `url` → Graylog base URL

## Scripts

### `scripts/graylog_search.py` — Standalone CLI

Zero Hermes dependencies. Pure CLI with argparse. Use this when you just
want to query Graylog from a shell, cron, or any script.

```bash
python3 scripts/graylog_search.py --host <hostname|IP> --minutes <N> [options]

Required:
  --host, -H          Hostname or IP to search
  --minutes, -m       Look-back window in minutes

Auth (one of):
  --token, -t         Graylog Access Token
  --username          Graylog username (requires --password)
  --password          Graylog password (with --username)

Connection:
  --graylog-url, -g   Graylog URL (default: http://localhost:9000)
  --env-file          Path to .env file with GL_* vars

Filters:
  --app               Filter by application_name(s), comma-separated
  --level             Filter by loglevel(s), comma-separated

Output:
  --limit, -l         Max entries (default: 200)
  --csv [filename]    CSV output (omit filename for stdout)
  --json [filename]   JSON output (omit filename for stdout)
```

### `scripts/graylog.py` — Hermes / Python API

Provides `GraylogClient` for programmatic use within Hermes Agent or
any Python code.  Auto-resolves credentials from Vaultwarden first.

```python
from scripts.graylog import GraylogClient

# Auto-resolves creds from env / .env / vault
client = GraylogClient()

# Search
rows = client.search(host="myserver", minutes=30, limit=200)

# Output
print(client.format_table(rows))   # Pretty table
csv_data = client.format_csv(rows)  # CSV string
json_data = client.format_json(rows)  # JSON string
```

**Vaultwarden setup** (optional, Hermes ecosystem):

Create a Vaultwarden item named `graylog`:
- Login type, password field = Graylog Access Token
- Custom field `url` = Graylog base URL

The token will be resolved automatically — no CLI flags or env vars needed.

## Dependencies

| Dependency | Required | Install |
|-----------|----------|---------|
| Python 3 | Yes | System |
| `requests` | Yes | `pip install requests` |
| `tabulate` | No (recommended) | `pip install tabulate` |
| `vault-resolver` | No (Hermes only) | Part of Hermes Agent setup |

## Security

- **Credentials** are resolved on-demand — never stored in logs, never written
  to disk outside of `/dev/shm/hermes-env/` (when using Hermes+Vaultwarden).
- `.env` files should be `.gitignore`d and never committed to version control.
- HTTPS requests to Graylog use `verify=False` by default (self-signed certs
  are common in internal Graylog deployments). Override by editing the
  `fetch_logs()` call or setting an env var.
- The vault-resolver integration is **optional** — the skill works fully with
  CLI arguments, env vars, or `.env` files alone.

## Hermes Agent Integration

### Agent query (conversational)

> "Check Graylog logs for validator03 in the last hour, look for errors"

The Hermes agent will:
1. Load this skill
2. Create a `GraylogClient()` (auto-resolves creds from vault or env)
3. Call `client.search("validator03", minutes=60, level_filter=["error"])`
4. Format and present the results

### Cron job for periodic checks

```bash
hermes cron create \
  --name "graylog-daily-check" \
  --schedule "0 8 * * *" \
  --skills graylog-search \
  --prompt "Query Graylog for errors on all production hosts in the last 24h. Summarize any critical patterns."
```

## Publishing / Exporting

To publish this skill:

1. Remove any `.env` files and hardcoded paths
2. Keep `.env.example` as documentation
3. The vault item name ("graylog") is configurable via
   `GraylogClient(vault_item=...)` or the `VAULT_RESOLVER` env var
4. All paths are relative within the skill directory
5. The `graylog_search.py` script is fully standalone (only requires `requests`)

## Changelog

- **1.0.0** — Initial public release: refactored credential resolution,
  removed hardcoded paths, added `metadata.openclaw`, publication-ready docs.

## Examples of requests that should trigger this skill

- "Check Graylog for host database-01 in the last hour"
- "Search for errors on the nginx servers in the last 30 minutes"
- "Export the last 24h of logs from 10.0.0.50 to CSV"
- "What logs does the solana validator have in Graylog right now?"
