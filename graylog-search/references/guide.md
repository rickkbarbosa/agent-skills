# Graylog Search — Extended Reference Guide

## Overview

Graylog is an open-source log management / SIEM (Security Information and Event
Management) platform. This skill provides tools to query the Graylog REST API
for logs matching a hostname or IP within a recent time window.

## How It Works

```
User / Agent
    │
    ▼
graylog_search.py / graylog.py
    │
    ├── Credential resolution: CLI → env → .env → Vaultwarden
    │
    ▼
Graylog REST API
  /api/search/universal/relative
  ?query=(source:"host" OR message:"host")
  &range=1800 (30min in seconds)
  &limit=200
    │
    ▼
Formatted output: table | CSV | JSON
```

## Credential Resolution Order

Both `graylog_search.py` and `graylog.py` resolve credentials in this order
(first match wins):

1. **CLI flags** — `--token`, `--username`+`--password`, `--graylog-url`
2. **Environment variables** — `GL_TOKEN`, `GL_URL`, `GL_USERNAME`, `GL_PASSWORD`
3. **.env file** — auto-detected: `GRAYLOG_ENV_FILE` → `.env` → `graylog.env`
4. **Vaultwarden** — item `graylog` with:
   - `login.password` → resolved as `graylog/password`
   - field `url` → resolved as `graylog/url`
   - (optional) field `username` + `password` for Basic Auth

## Vault Item Setup

To use vault-resolver (recommended for Hermes):

1. Create an item named `graylog` in Vaultwarden
2. Set type to Login
3. In the password field, put your Graylog Access Token
4. Add a custom field `url` with the Graylog base URL
   (e.g., `https://graylog.example.com`)

Optionally, for Basic Auth fallback, add custom fields `username` and `password`.

## Filters

### application_name (--app)

Filter by which application emitted the log. Common values:

| Application    | Description                          |
|----------------|--------------------------------------|
| `nginx`        | Web server                           |
| `httpd`        | Apache web server                    |
| `sshd`         | SSH daemon                           |
| `systemd`      | System services                      |
| `consensus`    | Ethereum consensus client (Lighthouse) |
| `geth`         | Ethereum execution client            |
| `docker`       | Container runtime                    |

Comma-separated multiple values: `--app nginx,httpd`

### loglevel (--level)

Filter by log severity. Graylog uses numeric levels (0–7):

| Level | Numeric | Description      |
|-------|---------|------------------|
| EMERG | 0       | System unusable  |
| ALERT | 1       | Immediate action |
| CRIT  | 2       | Critical         |
| ERROR | 3       | Error            |
| WARN  | 4       | Warning          |
| NOTICE| 5       | Normal but significant |
| INFO  | 6       | Informational    |
| DEBUG | 7       | Debug            |

Filter examples: `--level 3` (errors only), `--level 3,4` (errors + warnings),
`--level error,warning` (case-insensitive fallback).

## Output Formats

### Table (default)

```
+---------------------+---------------------------+--------------------+-------+----------+
| timestamp           | source                    | application_name   | level | message  |
+---------------------+---------------------------+--------------------+-------+----------+
| 2025-10-06 14:23:01 | myserver                  | nginx              | 3     | ...      |
+---------------------+---------------------------+--------------------+-------+----------+
```

### CSV (--csv)

For importing into spreadsheets or further processing.

```
timestamp,source,application_name,level,message
2025-10-06 14:23:01,myserver,nginx,3,connection refused...
```

### JSON (--json)

Structured output for programmatic consumption:

```json
[
  {
    "timestamp": "2025-10-06 14:23:01",
    "source": "myserver",
    "application_name": "nginx",
    "level": "3",
    "message": "connection refused ..."
  }
]
```

## Common Use Cases

### Investigate a host alert

```bash
# Check last 30 minutes for errors on a host
python3 scripts/graylog_search.py --host myserver --minutes 30 --level 3

# Longer window with more results
python3 scripts/graylog_search.py --host myserver --minutes 120 --limit 1000
```

### Compare across hosts

```bash
# Run sequentially and diff the JSON outputs
python3 scripts/graylog_search.py -H host-a -m 60 --json > host-a.json
python3 scripts/graylog_search.py -H host-b -m 60 --json > host-b.json
diff <(jq '.[].message' host-a.json) <(jq '.[].message' host-b.json)
```

### Application-specific troubleshooting

```bash
# Only nginx logs from a host
python3 scripts/graylog_search.py -H host-web-01 -m 30 --app nginx

# Only errors from any source
python3 scripts/graylog_search.py -H 10.0.0.50 -m 60 --level 3 --csv
```

### Export for analysis

```bash
# Save to CSV for spreadsheet
python3 scripts/graylog_search.py -H validator03 -m 120 --csv validator03-logs.csv

# Save to JSON for further processing
python3 scripts/graylog_search.py -H validator03 -m 120 --json validator03-logs.json
```

## Programmatic Use (from Hermes)

```python
from graylog import GraylogClient

client = GraylogClient()

# Simple search
rows = client.search("myserver", minutes=30)

# With filters
rows = client.search(
    host="myserver",
    minutes=60,
    limit=500,
    app_filter=["nginx", "sshd"],
    level_filter=["3", "4"],
)

# Format output
print(client.format_table(rows))
# or
csv_data = client.format_csv(rows)
# or
json_data = client.format_json(rows)

# Check auth source
print(f"Auth source: {client.auth_source}")  # vaultwarden, env, or env_file
```

## Hermes Cron Job Example

Schedule a recurring check for errors on a critical host:

```bash
hermes cron create \
  --name "graylog-validator-errors" \
  --schedule "0 */6 * * *" \
  --skills graylog-search \
  --prompt "Check Graylog for errors on a critical host in the last 30 minutes. Summarize any critical issues found."
```

## Security Notes

- The `verify=False` SSL context is used for HTTPS requests (internal Graylog
  instances commonly use self-signed certificates). For production environments
  with valid TLS, edit `_make_request()` to use `ssl.create_default_context()`.
- Credentials are never written to logs or disk.
- When using vault-resolver, tokens are held in memory only for the duration
  of the API call and then discarded.
- The `.env` file approach is intended for local/development use only.
  In production environments, prefer CLI flags or env vars set by your
  orchestration layer.

## Dependencies

| Component    | Required | Notes                              |
|--------------|----------|------------------------------------|
| Python 3.8+  | Yes      | Tested on 3.10–3.13                |
| `vault-resolver` | No   | For Vaultwarden integration        |

**Zero pip packages.** All HTTP, JSON, CSV, and table formatting use Python
stdlib (`urllib.request`, `json`, `csv`, `argparse`, `base64`).

## Troubleshooting

### "No credentials found"

- Set `GL_URL` and `GL_TOKEN` env vars
- Pass `--graylog-url` and `--token` as CLI args
- Create Vaultwarden item `graylog` with password + url field
- Check if `.env` file exists and contains the vars

### "Error 401" from Graylog

Token expired or invalid. Generate a new token in Graylog UI:
- System → Users → your-user → Tokens → Create new token

### "Error 403" from Graylog

The token/user doesn't have search permissions:
- Check user roles in Graylog: needs at least "Reader" role

### Connection refused / timeout

- Verify Graylog URL is correct and reachable
- Check if Graylog is running
- Check firewall rules

### "No logs found"

- Verify hostname matches exactly (case-sensitive in Graylog)
- Increase `--minutes` window
- Remove `--app` or `--level` filters to broaden search
- Increase `--limit` (default 200)

### Slow queries

- Reduce `--minutes` window
- Add `--app` or `--level` filters to narrow results
- Reduce `--limit` (max practical ~5000)
- Check Graylog server load / index health
