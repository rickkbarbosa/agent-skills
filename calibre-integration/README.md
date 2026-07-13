# calibre-integration

> Calibre Web integration via MCP + calibredb — search, audit, shelves, and metadata writing.

**This is the Hermes Agent skill only.** For the full project (Docker deployment,
MCP sidecar, examples, architecture diagram), see:
**[github.com/rickkbarbosa/calibre-mcp-skill](https://github.com/rickkbarbosa/calibre-mcp-skill)**

## Contents

- `SKILL.md` — Dual-platform skill specification (Hermes + OpenClaw)
- `scripts/calibre-cli.py` — Standalone CLI (OPDS, Python stdlib, zero deps)
- `scripts/calibre-mcp.py` — MCP via JSON-RPC (requires HTTP POST to sidecar)
- `.env.example` — Credential template

## Quick Start

```bash
# Search books (OPDS direct — no MCP needed)
python3 scripts/calibre-cli.py search "Asimov" --url http://calibre-web:8083

# With env vars
export CALIBRE_WEB_URL="http://calibre-web:8083"
export CALIBRE_WEB_USER="admin"
export CALIBRE_WEB_PASS="admin123"

python3 scripts/calibre-cli.py search "Asimov"
```

For full deployment — Docker Compose, MCP sidecar, examples — visit:
**[github.com/rickkbarbosa/calibre-mcp-skill](https://github.com/rickkbarbosa/calibre-mcp-skill)**
