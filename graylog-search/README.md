# graylog-search 1.0.0

Query Graylog SIEM logs by hostname or IP — from CLI, scripts, or AI agents.

## What this skill does

- 🔍 **Search** Graylog logs for any hostname or IP in the last N minutes
- 🎯 **Filter** by application name (`nginx`, `sshd`, etc.) and log level
- 📤 **Export** results as pretty table (terminal), CSV, or JSON
- 🔐 **Flexible auth** — CLI flags, env vars, `.env` file, or Vaultwarden
- 🤖 **Hermes Agent ready** — use via conversational AI or cron jobs

## Scope

### Included in 1.0.0

- Host-based log search (matches `source` and `message` fields)
- Configurable time window (last N minutes)
- Application and level filters
- Three output formats (table, CSV, JSON)
- Multiple credential sources
- Standalone CLI + Python API

### Not included

- Real-time streaming / log tailing
- Cross-host aggregation or dashboards
- Graylog configuration (streams, index sets, pipelines)

## Artifact for publication

```
graylog-search.skill       ← Primary artifact
graylog-search.skill.sha256 ← Integrity checksum
```

## Release contents

```
graylog-search/
├── SKILL.md                     ← Skill specification
├── .env.example                 ← Credential template
├── README.md                    ← This file
├── release.json                 ← Publication metadata
├── scripts/
│   ├── graylog_search.py        ← Standalone CLI (no Hermes needed)
│   └── graylog.py               ← Hermes wrapper + Python API
└── references/
    └── guide.md                 ← Extended usage reference
```

## Quick start

```bash
pip install requests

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
```

## Metadata

| Field | Value |
|-------|-------|
| **Slug** | `graylog-search` |
| **Display name** | `graylog-search` |
| **Version** | `1.0.0` |
| **Tags** | `graylog, siem, logs, observability, devops, security` |

**Short description:**

> Query Graylog SIEM logs by hostname or IP with flexible credential sources and multiple output formats.

**Changelog (1.0.0):**

> Initial public release — refactored credential resolution, removed hardcoded paths, added Hermes Agent integration, publication-ready documentation and packaging.
