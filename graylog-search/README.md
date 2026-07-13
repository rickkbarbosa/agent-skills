# graylog-search 2.0.0

Query Graylog SIEM logs by hostname or IP — from CLI, scripts, or AI agents.

**Python stdlib only** — no `pip install` required.

## What this skill does

- 🔍 **Search** Graylog logs for any hostname or IP in the last N minutes
- 🎯 **Filter** by application name (`nginx`, `sshd`, `consensus`, etc.) and log level
- 📤 **Export** results as pretty table (terminal), CSV, or JSON
- 🔐 **Flexible auth** — CLI flags, env vars, `.env` file, or Vaultwarden
- 🤖 **Hermes Agent ready** — use via conversational AI or cron jobs
- 📦 **Zero dependencies** — Python stdlib only

## Architecture

![Architecture diagram](docs/diagrama.svg)

```
                    ┌─────────────────────────────────────┐
                    │       Credential Resolution          │
                    │  CLI args → env vars → .env → vault  │
                    └─────────────────────────────────────┘
                                │
                    ┌─────────────────────────────────────┐
                    │         graylog_search.py            │
                    │      (standalone CLI, stdlib)        │
                    └─────────────────────────────────────┘
                                │
                    ┌─────────────────────────────────────┐
                    │     Graylog REST API                 │
                    │  /api/search/universal/relative      │
                    │  ?query=(source:"host" OR ...)       │
                    │  &range=1800 &limit=200              │
                    └─────────────────────────────────────┘
                                │
                    ┌─────────────────────────────────────┐
                    │  Output: table │ CSV │ JSON          │
                    └─────────────────────────────────────┘
```

## Quick Start

```bash
# No pip install needed — just Python 3

# Search last 30 minutes for a host
python3 scripts/graylog_search.py \
    --host myserver \
    --minutes 30 \
    --graylog-url https://graylog.example.com \
    --token "your-access-token"

# With filters, CSV export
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

## Features

- ✅ **Host search** — matches `source` and `message` fields in Graylog
- ✅ **Flexible time window** — last N minutes (any value)
- ✅ **Application filter** — narrow by application name (`--app`)
- ✅ **Log level filter** — filter by severity (`--level`)
- ✅ **Multiple output formats** — table, CSV, JSON
- ✅ **Multiple auth methods** — access token, basic auth
- ✅ **Credential chain** — CLI → env → .env → Vaultwarden
- ✅ **Hermes compatible** — works with AI agents and cron jobs
- ✅ **Zero pip packages** — Python stdlib all the way

## Prerequisites

| Requirement | Notes |
|-------------|-------|
| Python 3.8+ | Tested on 3.10–3.13 |
| Graylog 4.x+ | REST API v1 |
| Graylog Access Token | Create via UI: System → Users → Tokens |

## Configuration

### Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `GL_URL` | Yes | Graylog base URL (e.g. `https://graylog.example.com`) |
| `GL_TOKEN` | Yes* | Graylog Access Token |
| `GL_USERNAME` | No | Graylog username (alternative to token) |
| `GL_PASSWORD` | No | Graylog password (requires `GL_USERNAME`) |

\* Either `GL_TOKEN` or `GL_USERNAME`+`GL_PASSWORD` is required.

### Credential Resolution Chain

```
1. CLI flags (--token, --username, --password, --graylog-url)
2. Environment variables (GL_TOKEN, GL_URL, GL_USERNAME, GL_PASSWORD)
3. .env file (GRAYLOG_ENV_FILE → .env → graylog.env)
4. Vaultwarden (item "graylog", vault-resolver CLI)
```

## Usage

### CLI

```bash
# Basic search
python3 scripts/graylog_search.py -H myserver -m 30

# With all filters
python3 scripts/graylog_search.py \
    -H myserver \
    -m 120 \
    --app nginx,sshd \
    --level error,warning \
    --limit 500 \
    --csv output.csv
```

### Python API (programmatic)

```python
from graylog import GraylogClient

client = GraylogClient()
rows = client.search(host="myserver", minutes=30, limit=100)

# Table output
print(client.format_table(rows))

# CSV string
csv_data = client.format_csv(rows)

# JSON string
json_data = client.format_json(rows)

print(f"Auth source: {client.auth_source}")  # vaultwarden, env, or env_file
```

### Hermes Agent (conversational)

```
> Check Graylog for host validator03 in the last hour, look for errors

The agent loads the skill, resolves credentials, queries the API,
and presents results formatted as a table.
```

## Plans / Limits

| Aspect | Scope |
|--------|-------|
| Time window | Any value (seconds precision via `--minutes`) |
| Max results | Configurable via `--limit` (default 200) |
| Output formats | Table, CSV, JSON |
| Auth methods | Token, Basic Auth |
| Credential sources | 4 (CLI, env, .env, vault) |
| Filters | application_name, log level |

## Project Structure

```
graylog-search/
├── SKILL.md                     ← Skill specification (dual-platform)
├── README.md                    ← This file
├── .gitignore                   ← Secrets, Python, OS artifacts
├── .env.example                 ← Credentials template
├── release.json                 ← Publication metadata
├── scripts/
│   ├── graylog_search.py        ← Standalone CLI (Python stdlib)
│   └── graylog.py               ← Hermes wrapper + Python API
├── docs/
│   └── diagrama.svg             ← Architecture diagram
├── examples/
│   └── usage-basic.sh           ← Basic usage examples
└── references/
    └── guide.md                 ← Extended usage reference
```

## Multi-platform

### Hermes Agent

```bash
hermes cron create \
  --name "graylog-check" \
  --schedule "0 */6 * * *" \
  --skills graylog-search \
  --prompt "Check Graylog for errors on production hosts in the last 30m"
```

### OpenClaw / mcporter

```bash
mcporter run graylog-search --host myserver --minutes 30
```

### Standalone

Works on any system with Python 3 — no pip, no Hermes, no OpenClaw needed.

## Troubleshooting

### "No credentials found"
- Set `GL_URL` and `GL_TOKEN` env vars, or
- Pass `--graylog-url` and `--token` as CLI args, or
- Create Vaultwarden item `graylog` with password + url field

### "Error 401" from Graylog
- Token expired or invalid. Generate a new one in Graylog UI.

### "Error 403" from Graylog
- User doesn't have search permissions. Needs at least "Reader" role.

### Slow queries
- Reduce `--minutes` window
- Add `--app` or `--level` filters
- Reduce `--limit` (default 200)

## References

- [Extended usage guide](references/guide.md)
- [Example scripts](examples/usage-basic.sh)

## License

MIT — Rickk Barbosa
