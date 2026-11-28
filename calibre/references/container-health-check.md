# Container Health Check — Calibre Stack

> Diagnostics for when calibre-web and/or calibre-mcp containers are missing,
> stopped, or unreachable. Extracted from real cron monitoring sessions.

## Quick check

```bash
# Container running?
DOCKER_HOST=unix:///var/run/docker.sock docker ps \
  --filter name=calibre-web --format '{{.Names}} {{.Status}}'

# Fallback: stopped containers?
DOCKER_HOST=unix:///var/run/docker.sock docker ps -a \
  --filter name=calibre-web --format '{{.Names}} {{.Status}}'
```

## Container doesn't exist at all

If `docker ps -a` returns nothing for calibre-web:

```bash
# 1. Check images still exist
DOCKER_HOST=unix:///var/run/docker.sock docker images \
  --format '{{.Repository}} {{.Tag}}' | grep -iE 'calibre|linuxserver'

# 2. Check network still exists
DOCKER_HOST=unix:///var/run/docker.sock docker network inspect calibre-web_default \
  2>/dev/null | python3 -c "import sys,json; d=json.load(sys.stdin); print('Containers:', list(d[0].get('Containers',{}).keys()) if d[0].get('Containers') else 'None')"

# 3. Check compose file exists
ls ./docker/docker-compose.yml
ls ./docker/  # entire dir

# 4. Check if docker compose is installed
which docker-compose 2>/dev/null
docker compose version 2>/dev/null
```

## Docker compose not available

If compose is not installed (no binary, no plugin), containers can't be started
through the standard workflow. Report to the user.

## Volume mount is a placeholder

The docker-compose.yml may have a literal placeholder mount:

```yaml
volumes:
  - /path/to/your/books:/books    # ← never configured!
```

Symptoms:
- `/books/` does not exist on the host
- Container was created and books were mounted from a real path elsewhere
- Without the container running, the books path is unknowable from the host

If the container exists and is running, check the actual mount:

```bash
DOCKER_HOST=unix:///var/run/docker.sock docker inspect calibre-web \
  --format '{{range .Mounts}}{{.Source}} → {{.Destination}}{{"\n"}}{{end}}'
```

## Library state is only queryable from inside the container

If the container is gone, the library state (book count, metadata, etc.) is
**inaccessible** — `calibredb`, SQLite, MCP, and OPDS all require the container
running. The best you can do is report the last known state from a prior session
and flag that the container needs to be brought up.

## Persistent-state pattern for cron monitoring

When a cron job finds containers down repeatedly across sessions:

1. **First occurrence**: Report fully — container, images, network, compose status.
2. **Second consecutive**: Report briefly — "Still down, no change since [date]."
3. **Third+ consecutive**: Use `[SILENT]` — nothing has changed, no new info to deliver.

Cron agents **must** search the session DB (`session_search(query="calibre")`) to
check if the down state was already reported before deciding what to say. If the
most recent cron session already reported containers down, the current report is
a repeat — handle per the escalation above.
