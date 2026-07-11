# Graylog Search — Extended Reference Guide

## Overview

Graylog is an open-source log management / SIEM (Security Information and Event
Management) platform. This skill provides tools to query the Graylog REST API
for logs matching a hostname or IP within a recent time window.

## How It Works

```
User query → graylog.py (vault-resolver → creds) → Graylog REST API
                                                    /api/search/universal/relative
                                                    ?query=(source:"host" OR message:"host")
                                                    &range=1800 (30min in seconds)
                                                    &limit=200
                                                    ↓
                         Formatted output: table | CSV | JSON | inline summary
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
- `nginx`, `httpd`, `apache` — web servers
- `sshd`, `systemd` — system services
- `geth`, `lighthouse` — ethereum consensus clients
- `docker`, `containerd` — container runtimes

Comma-separated multiple values: `--app nginx,httpd`

### loglevel (--level)
Filter by log severity level. Common Graylog levels:
- `error`, `err` — Errors
- `warning`, `warn` — Warnings
- `info` — Informational
- `debug` — Debug

Comma-separated: `--level error,warning`

## Output Formats

### Table (default)
```
+---------------------+---------------------------+--------------------+-------+----------+
| timestamp           | source                    | application_name   | level | message  |
+---------------------+---------------------------+--------------------+-------+----------+
| 2025-10-06 14:23:01 | myserver | nginx              | error | ...      |
+---------------------+---------------------------+--------------------+-------+----------+
```

### CSV (--csv)
Useful for importing into spreadsheets or further processing.

### JSON (--json)
Structured output for programmatic consumption:
```json
[
  {
    "timestamp": "2025-10-06 14:23:01",
    "source": "myserver",
    "application_name": "nginx",
    "level": "error",
    "message": "connection refused ..."
  }
]
```

## Common Use Cases

### Investigate a host alert
```
# Check last 30 minutes for errors on a host
python3 graylog_search.py --host myserver --minutes 30 --level error

# Longer window with more results
python3 graylog_search.py --host myserver --minutes 120 --limit 1000
```

### Compare across hosts
```
# Run sequentially and diff the JSON outputs
python3 graylog_search.py -H host-a -m 60 --json > host-a.json
python3 graylog_search.py -H host-b -m 60 --json > host-b.json
```

### Application-specific troubleshooting
```
# Only nginx logs from a host
python3 graylog_search.py -H host-web-01 -m 30 --app nginx

# Only errors from any source
python3 graylog_search.py -H 10.0.0.50 -m 60 --level error --csv
```

### Export for analysis
```
# Save to CSV for spreadsheet
python3 graylog_search.py -H validator03 -m 120 --csv validator03-logs.csv

# Save to JSON for further processing
python3 graylog_search.py -H validator03 -m 120 --json validator03-logs.json
```

## Programmatic Use (from Hermes)

```python
from scripts.graylog import GraylogClient

client = GraylogClient()

# Simple search
rows = client.search("myserver", minutes=30)

# With filters
rows = client.search(
    host="myserver",
    minutes=60,
    limit=500,
    app_filter=["nginx", "sshd"],
    level_filter=["error", "warning"],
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

- The `verify=False` flag is set on HTTPS requests (internal Graylog instances
  commonly use self-signed certificates). For production environments with valid
  TLS, you can change this to `verify=True`.
- Credentials are never written to logs or disk.
- When using vault-resolver, tokens are held in memory only for the duration
  of the API call and then discarded.
- The `.env` file approach is intended for local/development use only.
  In production environments, prefer CLI flags, dedicated secrets manager, or
  env vars set by your orchestration layer.

## Dependencies

| Package | Required | Notes |
|---------|----------|-------|
| `requests` | Yes | HTTP client for Graylog API |
| `tabulate` | No | Prettier table formatting (recommended) |
| `vault-resolver` | No | For on-demand vault credential resolution in Hermes |

Install: `pip install requests tabulate`

## Troubleshooting

### "No credentials found"
- Check if Vaultwarden has item `graylog` with password + field `url`
- Check if `GL_URL` and `GL_TOKEN` are set in env or .env file
- Run with explicit `--token` and `--graylog-url` to isolate the issue

### "Error 401" from Graylog
- Token expired or invalid. Generate a new token in Graylog UI.
- For Basic Auth, verify username/password are correct.

### "Error 403" from Graylog
- The token/user doesn't have search permissions.
- Check user roles in Graylog: need at least "Reader" role.

### Slow queries
- Reduce `--minutes` window
- Add `--app` or `--level` filters to narrow results
- Reduce `--limit` (default 200, max practical ~5000)
