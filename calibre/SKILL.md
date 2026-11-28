---
name: calibre-integration
description: "Operate a Calibre-Web library: MCP/OPDS search, calibredb metadata writes, cover and duplicate audits, batch import and trash recovery"
version: 2.0.1
tags: [calibre, mcp, calibredb, books, metadata, casaos-library]
metadata:
  hermes:
    tags:
      - calibre
      - mcp
      - calibredb
      - books
    category: devops
    requires_toolsets: [terminal]
  openclaw:
    os: [linux, darwin]
    requires:
      bins: [python3]
      optional_bins: [mcporter, curl]
    install:
      pip: null
---

# Calibre Integration

> Comparing Calibre Web with Kavita/Komga/ROMM and choosing the stack: `casaos-library` skill.

> Operating Calibre Web via MCP (reading) and `calibredb` (metadata writing).

## ⚡ Note — Tools may or may not be loaded

**Try using the MCP tools first.** The 10 Calibre tools are loaded
as native tools via `mcp_servers` in `config.yaml`. If they are available:

❌ **Don't do:** connect to SSE, perform a handshake, assemble JSON-RPC
✅ **Do:** call `search_books(query="Asimov", limit=5)` directly

**If the MCP did not load** (tool `search_books` does not exist), don't insist —
go straight to the OPDS fallback. The MCP may fail to load because of
hostname resolution problems between containers on the same Docker network, without the
sidecar being down — check whether `calibre-mcp:8085` responds before
debugging config.yaml.

## Prerequisites

- Docker Compose running Calibre Web + MCP Sidecar
- `mcp_servers.calibre-web` configured in the Hermes profile's `config.yaml`
- `calibre-integration` skill loaded in the Hermes profile
- `docker exec` accessible for `calibredb` commands

### ⚠️ Docker socket proxy may fail

The `docker` CLI may be configured for TCP (`docker-socket-proxy:2375`)
and this proxy may be down. Symptom: `error during connect: lookup
docker-socket-proxy`.

**Immediate fix:** use the UNIX socket directly:

```bash
# 🔧 Two equivalent ways:
# Way 1: -H flag (already documented)
docker -H unix:///var/run/docker.sock ps

# Way 2: env var (useful when you can't change the flag, e.g. compose)
DOCKER_HOST=unix:///var/run/docker.sock docker ps
```

The socket **exists** (`/var/run/docker.sock`, group `hostdocker`) even when
the proxy does not respond. Test with `ls -la /var/run/docker.sock` before assuming
that Docker is down.

**⚠️ The terminal environment already sets `DOCKER_HOST=tcp://docker-socket-proxy:2375`**
by default. If you need the UNIX socket, override the env var on every command.
The `-H` flag also works and takes precedence over the env var.

## Configuration in Hermes

In the profile's `config.yaml`:

```yaml
tools:
  mcp_servers:
    calibre-web:
      url: "http://calibre-mcp:8085/sse"

skills:
  - calibre-integration
```

## 🔁 Fallback: MCP did not load — use OPDS via calibre-cli.py

When `search_books` and the other MCP tools are not available,
use the standalone `calibre-cli.py` script that connects directly to the OPDS
of Calibre Web (plain HTTP, no dependencies beyond the Python stdlib).

### ⚠️ Hostname `calibre-web` may not resolve

From the Hermes container, `calibre-web` may fail with
`Name or service not known` even on the same Docker network.
Fix: discover the gateway by pinging the sidecar:

```bash
ping -c1 calibre-mcp   # → <sidecar-ip>  → gateway is <gateway-ip>
```

Use **the gateway IP (`.1`) instead of the hostname** both in `--url`
and in direct `curl` calls. All IPs on the network respond on 8083 because
of Docker's NAT, but the gateway is the stable address.

### 📖 Detailed reference

See `skill_view(name='calibre-integration', file_path='references/opds-raw-access.md')`
for the full flow: search, extracting the real ID from the DB, parsing OPDS XML,
and direct curl commands.

### Pre-check — is the MCP sidecar responding?

```bash
curl -s -m3 http://calibre-mcp:8085/ 2>&1
# → "Not Found" (404) = sidecar OK, but tools didn't load
# → "Name or service not known" = sidecar down
```

### Search commands via OPDS

```bash
# Search books (10 results by default)
cd <skill-dir>
python3 scripts/calibre-cli.py \
  --url http://<GATEWAY_IP>:8083 \
  --user admin --password PASSWORD \
  search "Stephen King"

# View a book's details by ID
python3 scripts/calibre-cli.py \
  --url http://<GATEWAY_IP>:8083 \
  --user admin --password PASSWORD \
  details 7520

# List shelves
python3 scripts/calibre-cli.py \
  --url http://<GATEWAY_IP>:8083 \
  --user admin --password PASSWORD \
  shelves
```

### ⚠️ Known quirks

- **Hostname `calibre-web` may not resolve** from the Hermes container,
  even on the same Docker network. Use the Docker gateway IP
  (e.g. `<gateway-ip>`) instead of the hostname.
- **Explicit authentication required** — the OPDS asks for Basic Auth.
  Default credentials: `admin / <password>`.
- **Several IPs on the network respond on port 8083** — always use the gateway
  (`.1`) for OPDS access.
- Credentials may come from: CLI flags → env vars → `.env` → defaults.
- The script is at `scripts/calibre-cli.py`.

## Extract Book Files (physical download)

When the user asks for **the book file** (not the text, the epub/mobi):

### 🧭 Format preference: PDF

The user prefers to receive books **as PDF** (not MOBI/EPUB) for compatibility
with Telegram, WhatsApp, Discord and other devices. MOBI does not render in
chat previews, PDF does.

Whenever you are about to deliver a book, check whether a PDF version exists. If it does not
exist, convert it with `ebook-convert`:
```bash
docker exec calibre-web ebook-convert book.mobi /tmp/book.pdf
```

Or, if the file is already on the host, use ffmpeg or another local converter.
Never deliver MOBI as the first option.

### 📤 Export the EPUB for translation/batch analysis

When the request is for the **file** (translating the book, extracting text, processing in
a script), export instead of downloading through the UI — more reliable and the path comes out
ready:

```bash
# ID from the database (a known title is safer than fuzzy search)
DOCKER_HOST=unix:///var/run/docker.sock docker exec calibre-web \
  sqlite3 /books/metadata.db "SELECT id,title FROM books WHERE title LIKE '%<excerpt>%';"

# export (--library-path is required)
DOCKER_HOST=unix:///var/run/docker.sock docker exec calibre-web \
  calibredb export <ID> --to-dir /tmp/exp --library-path /books
```

To pull large files from a Docker running on a **remote host**, a single
stream does the job (no need for scp or permissions in the remote /tmp):

```bash
ssh -F /dev/null <user>@<HOST> 'DOCKER_HOST=unix:///var/run/docker.sock \
  docker exec calibre-web base64 /tmp/exp/<ID>/Book.epub' | base64 -d > Book.epub
```

Same technique on the way back, to bring a PDF converted inside the container (30 MB+ goes through fine).

If the final goal is to **translate the entire book**, the complete recipe (validation
gates, EPUB reconstruction, PDF conversion with `ebook-convert`) is in the
`media-content-pipeline` skill.

### 🔹 via `docker cp` (escape hatch — always works)

The Calibre-Web HTTP download route (`/download/{id}/{format}/{id}.{format}`)
may return 404 even with a valid session. The reliable method is copying straight
from the container:

```bash
# 1. Find the file in the container
docker -H unix:///var/run/docker.sock exec calibre-web sh -c \
  "find /books -name '*belas*' -o -name '*adormecidas*' 2>/dev/null"

docker -H unix:///var/run/docker.sock exec calibre-web ls -la "/books/Stephen King/"

# 2. Copy to the host
docker -H unix:///var/run/docker.sock cp \
  calibre-web:/books/BelasAdormecidas.mobi /tmp/belas_adormecidas.mobi
```

### ⚠️ File structure quirks

- **Files may sit in the `/books/` root** next to `metadata.db`, instead of
  inside the author/title folder. Real example: `BelasAdormecidas.mobi` loose in
  `/books/` while the folder `Stephen King/Belas adormecidas (3)/` only has
  `cover.jpg`.
- **Author/title folders may be empty** (only `cover.jpg` or empty) if
  the files were imported in a non-standard way.
- **Always use `find` to locate files** — do not trust Calibre's directory
  structure as the only source.

### 🔹 via HTTP (Calibre-Web)

If the HTTP download works, the URL is:

```
http://calibre-web:8083/download/{id}/{format}/{id}.{format}
http://calibre-web:8083/opds/download/{id}/{format}/
```

But these may fail — check with `curl -v` and
`Location:` if there is a redirect. When they fail, go to `docker cp`.

## Quick check (test whether it is working)

```python
# If these tools exist, the MCP is connected:
#   search_books, get_book_details, list_shelves, list_books_missing,
#   create_shelf, delete_shelf, add_book_to_shelf,
#   remove_book_from_shelf, set_shelf_public
#
# Test:
#   search_books(query="a", limit=3)
#   → should return 3 books from the library
```

## 🩺 Pre-Flight: Container Check (first step)

**Before any operation, check that the containers exist and are running.**
Containers may stop between sessions (e.g. Docker restart, crash, manual stop)
without the agent knowing. Skipping this check leads to confusing errors.

```bash
# 1. Does the container exist?
DOCKER_HOST=unix:///var/run/docker.sock docker ps \
  --filter name=calibre-web --format '{{.Names}} {{.Status}}'

# 2. If not found, try ps -a (it may be stopped):
DOCKER_HOST=unix:///var/run/docker.sock docker ps -a \
  --filter name=calibre-web --format '{{.Names}} {{.Status}}'
```

**Possible results:**

| Output | Meaning | Action |
|:------|:------------|:-----|
| `calibre-web Up X hours` | ✅ Running, continue to the flow below | — |
| `calibre-web Exited (0/137)` | ⛔ Stopped | `docker start calibre-web && sleep 3` |
| Empty (not even in `ps -a`) | ❌ Container does not exist | See the **"Container does not exist"** item below |
| `error during connect` | 🔧 Socket proxy down | Use `DOCKER_HOST=unix:///var/run/docker.sock` |

### Container does not exist — diagnosis

1. **Images on the host:** `DOCKER_HOST=unix:///var/run/docker.sock docker images | grep -iE 'calibre|linuxserver'`
2. **Docker network:** `DOCKER_HOST=unix:///var/run/docker.sock docker network ls | grep calibre`
3. **Compose file:** check whether `docker compose` or `docker-compose` is installed. The project's compose file lives at `./docker/docker-compose.yml`
4. **Books volume:** the compose uses `./calibre/config:/config` (relative to the compose dir) and some books mount. The real books path may be an unconfigured placeholder — check in the compose whether the mount is literally `:/path/to/your/books:/books`. If it is, the real path must be provided by the user.
5. **docker compose not available:** if there is no compose CLI, two options:
   - **Option A — Report to the user** (default): report that the stack must be brought up manually
   - **Option B — Recovery via `docker run`** (if the images exist and the books path is known): recreate the containers manually with the commands below

### 🚑 Recovery — manual docker run (no compose CLI)

If the compose CLI is not available but the images exist and the books path is known, recreate the containers with `docker run`:

```bash
# 1. Create the network (if it doesn't exist)
DOCKER_HOST=unix:///var/run/docker.sock docker network create calibre-web_default 2>/dev/null || true

# 2. Calibre-Web
DOCKER_HOST=unix:///var/run/docker.sock docker run -d \
  --name calibre-web \
  --hostname calibre-web \
  -e DOCKER_MODS=linuxserver/mods:universal-calibre \
  -e CLI_ARGS="--start-server --server-port 8084" \
  -e PGID=1000 \
  -e PUID=1000 \
  -e TZ=Etc/UTC \
  -p 8083:8083 \
  -p 8084:8084 \
  -v ./docker/calibre/config:/config \
  -v /path/to/your/books:/books \
  -v ./docker/exports:/tmp/book_export \
  --network calibre-web_default \
  --restart unless-stopped \
  linuxserver/calibre-web:latest

# 3. MCP sidecar
DOCKER_HOST=unix:///var/run/docker.sock docker run -d \
  --name calibre-mcp \
  -e CALIBRE_WEB_URL=http://calibre-web:8083 \
  -e CALIBRE_WEB_USER=admin \
  -e CALIBRE_WEB_PASS=<password> \
  -p 8085:8085 \
  --network calibre-web_default \
  --restart unless-stopped \
  calibre-web-calibre-mcp:latest

# ⚠️ Adjust the path `/path/to/your/books` to the real library directory
# ⚠️ The config directory will be created automatically by the bind mount
```

After bringing them up, verify with the pre-flight check. If the books path is not known (placeholder in the compose), do not attempt recovery — report to the user.

### If the container exists but the MCP did not load

Use the OPDS fallback (see the appropriate section below). The main decision flow
follows right after this check.

---

## Decision Flow — MCP vs calibredb

```
User asks something about Calibre
         │
         ▼
Are calibre-web and calibre-mcp running?  ── No ──►  Report and stop (or try start)
         │ Yes                                     (see the pre-flight check above)
         ▼
Does the operation WRITE metadata?  ── Yes ──►  calibredb (docker exec)
(tags, synopsis, title, importing a book)      →  docker exec calibre-web \
                                                     calibredb set_metadata \
                                                     <id> --field tags:"..."
         │
         ├── Does it READ metadata? ──────────►  MCP: search_books,
         │   (search, details, audit, shelves)      get_book_details, list_shelves,
         │                                         list_books_missing,
         │                                         create_shelf, add_book_to_shelf
         │
         └── Does it MANAGE shelves? ─────────►  MCP: create_shelf,
             (create, delete, add/remove book)     add_book_to_shelf,
                                                   set_shelf_public, etc.
```

## Commands — MCP (native tools)

Call them by name directly:

### Search Books
```
search_books(query="author:Asimov", limit=5)
```
Search syntax: `title:`, `author:`, `tag:`, `series:`, or free text.

### View Details
```
get_book_details(book_id=357)
```
Returns: title, authors, publisher, language, formats, has_cover, tags.

### Shelves
```
list_shelves()
create_shelf(name="Favorites", public=false)
get_shelf_contents(shelf_id=1)
add_book_to_shelf(shelf_id=1, book_id=357)
remove_book_from_shelf(shelf_id=1, book_id=357)
set_shelf_public(shelf_id=1, public=true)
delete_shelf(shelf_id=1)      # doesn't delete books, just the grouping
```

### Auditing
```
list_books_missing(field="cover")   # or "format", "tags"
```

## Commands — calibredb (via terminal)

Use `terminal` or `docker exec`:

```bash
# Write tags
docker -H unix:///var/run/docker.sock exec calibre-web \
  calibredb set_metadata 357 \
  --field tags:"fiction, science fiction"

# Write synopsis
docker -H unix:///var/run/docker.sock exec calibre-web \
  calibredb set_metadata 357 \
  --field comments:"New synopsis here"

# Update title
docker -H unix:///var/run/docker.sock exec calibre-web \
  calibredb set_metadata 357 \
  --field title:"Corrected Title"

# Import book
docker -H unix:///var/run/docker.sock exec calibre-web \
  calibredb add /books/file.epub \
  --author "Author" --title "Title" --tags "tag1, tag2"

# List collection (JSON)
docker -H unix:///var/run/docker.sock exec calibre-web \
  calibredb list --library-path /books --for-machine

# View current metadata
docker -H unix:///var/run/docker.sock exec calibre-web \
  calibredb show_metadata 357 --library-path /books

# Remove book
docker -H unix:///var/run/docker.sock exec calibre-web \
  calibredb remove --library-path /books 355 361 375
```

## 🔌 Remote Access via SSH

See `skill_view(name='calibre-integration', file_path='references/remote-troubleshooting.md')`
for the complete remote troubleshooting flow: empty UI, restore_database
on an external server, post-restore permissions, local/remote parity
comparison.

## 🔐 Calibre-Web Admin — Password Reset

When the admin can no longer access the web interface (this can happen
after `restore_database` or a lost password change), use the Calibre-Web CLI:

```bash
# Reset password — format: -s user:new_password
DOCKER_HOST=unix:///var/run/docker.sock docker exec calibre-web \
  python /app/calibre-web/cps.py -p /config/app.db -s admin:SenhaForte@2026!
```

### ⚠️ Password validation

Calibre-Web rejects weak passwords with `Password doesn't comply with
password validation rules`. Typical requirements: uppercase, lowercase,
number, special character, minimum 8 characters.

The test password `<password>` **does not pass**. Use something like `CalibreWeb@2026!`.

The `app.db` lives at `/config/app.db` inside the container (linuxserver/calibre-web).
The `-l` (list users) option tries to open a server on 8083 and fails with `Address already in use`,
but `-s` (set password) works without that problem.

### 📝 `--field` syntax: colon `:` vs equals `=`

`calibredb set_metadata` accepts two syntaxes for `--field`:

| Syntax | Example | Works? |
|:--------|:--------|:---------:|
| **Colon** | `--field title:"A Espera de Um Milagre"` | ✅ Yes |
| **Equals** | `--field title=A Time to Kill` | ❌ **No** — "is not a known field" |

**Always use `:` (colon)** between field and value, especially when the
value contains spaces. The `=` syntax makes the calibredb parser interpret the
entire value as part of the field name.

```bash
# ✅ Correct
calibredb set_metadata <id> --field title:"Complete Title"
calibredb set_metadata <id> --field authors:"Stephen King"
calibredb set_metadata <id> --field tags:"Fiction, Horror"

# ❌ Wrong — it will fail
calibredb set_metadata <id> --field title=Complete Title
```

### ⚠️ calibredb pitfalls

- **`--library-path /books` is required in every command** — `calibredb` does not
  have `library_path` saved in the headless container. Without it, you get
  `No saved library path`. Put it in **all** commands: `list`,
  `show_metadata`, `set_metadata`, `remove`, `export`, etc.
- **`--for-machine` returns only `id`, `authors`, `title`** — it brings no tags,
  formats, cover. Use `show_metadata <id> --library-path /books` to see
  the full record of a specific book.
- **"Another calibre program is running" — warning, not always an error.**
  calibredb emits this warning when Calibre-Web is active. Simple
  commands like `set_metadata --field tags:"..."` often work
  even with the warning — **verify the result in SQLite** after the command.
  Commands that fail (e.g. set_metadata with --field cover, or --field authors
  when the target author already exists and causes a UNIQUE constraint) require stopping the
  container to release the write-lock:
  ```bash
  docker stop calibre-web && sleep 1 && docker start calibre-web && sleep 2
  docker exec calibre-web calibredb set_metadata --library-path /books <id> ...
  ```
  Alternative: write straight to SQLite with the container running (INSERT/UPDATE
  into books_tags_link, books_authors_link, etc.) — it works because SQLite
  WAL mode allows concurrent reads.
- **`calibredb set_metadata --field cover:""` (empty path) raises `IsADirectoryError`**.
  To remove a cover, do not use `--field cover:` with an empty string. Instead:
  1. Delete the `cover.jpg` from disk: `rm "/books/\$path/cover.jpg"`
  2. Use Python to reset `has_cover=0`:
  ```python
  import os, sqlite3
  conn = sqlite3.connect('/books/metadata.db')
  c = conn.cursor()
  for bid in [LIST_OF_IDS]:
      c.execute('UPDATE books SET has_cover = 0 WHERE id = ?', (bid,))
  conn.commit()
  conn.close()
  ```
  (The container's `sqlite3` CLI fails with "no such function: title_sort" because
  of Calibre custom functions. Use Python or stop the container.)
- **`set_metadata --field cover:` sets `has_cover=1` even without writing the file**.
  The flag in the database is NOT a guarantee that `cover.jpg` exists on disk. Always
  verify after applying:
  ```bash
  ls -la "/books/\$(sqlite3 /books/metadata.db \"SELECT path FROM books WHERE id=\$ID\" 2>/dev/null)/cover.jpg"
  ```
  If the file does not exist or is 0 bytes, the cover is broken. Use
  `skill_view(name='calibre-integration', file_path='references/cover-audit.md')`
  for the full audit script.
- **`calibredb set_metadata --field cover:` sets `has_cover=1` even without writing the file**.
  The flag in the database is NOT a guarantee that `cover.jpg` exists on disk. Always
  verify after applying:
  ```bash
  ls -la "/books/$(sqlite3 /books/metadata.db "SELECT path FROM books WHERE id=$ID" 2>/dev/null)/cover.jpg"
  ```
  If the file does not exist or is 0 bytes, the cover is broken.

- **`calibredb add` in batch — two proven approaches**

  **Approach A — Sequential add (recommended, container running):**

  For batches of 100-500 books, sequential calls with `time.sleep(0.5)`
  between each one work **without stopping the container**. Real result:
  495 books, 0 failures, ~5 minutes.

  ```python
  for folder in new_folders:
      subprocess.run(
          ["docker", "exec", "calibre-web", "calibredb", "add", folder,
           "--library-path", "/books"],
          capture_output=True, timeout=60)
      time.sleep(0.5)
  ```

  **Approach B — Stop/start (legacy, one large batch):**

  1. `docker stop calibre-web` (releases the write-lock)
  2. `sleep 2` (gives the container time to stop completely)
  3. `docker start calibre-web` (container comes up, the web server does NOT grab
     the DB immediately — a ~15-30s window)
  4. `sleep 3` (gives the container time to become ready)
  5. `docker exec calibre-web calibredb add <PATHS> --with-library /books/ --automerge ignore`
  6. `docker restart calibre-web` (restarts with the web server)
  7. `sleep 5` (waits for the web server to become ready)

  ⚠️ **The timing between start and add is critical** — if you wait too long, the web
  server takes the lock. Run it immediately after `sleep 3`.

  ⚠️ **Full paths WITHOUT staging** works — `calibredb add` accepts
  direct paths like `/books/Author/Book (ID)/`. No need to copy to staging
  unless there is a permission problem.

  **Ghosts after add (always check):**

  After a batch `calibredb add`, 10-15% of the added books become
  format-less entries in the DB (ghosts). Always clean them up:

  ```bash
  GHOSTS=$(docker exec calibre-web sqlite3 /books/metadata.db \
    "SELECT GROUP_CONCAT(id,',') FROM books b WHERE NOT EXISTS (SELECT 1 FROM data d WHERE d.book=b.id);")
  if [ -n "$GHOSTS" ]; then
    docker stop calibre-web && sleep 2
    docker start calibre-web && sleep 3
    docker exec calibre-web calibredb remove --library /books/ $GHOSTS
    docker restart calibre-web
  fi
  ```

- **`calibredb remove` moves to `.caltrash`** — it is not permanent cleanup.
  The command moves the book directory to `.caltrash/b/` inside the
  library. The physical file is not lost. To actually delete:
  ```bash
  calibredb remove --permanent --library /books/ <id>
  ```
  Or, to recover books from the trash after removal, see
  the "`.caltrash` recovery" section below.

- **Recovery: `calibredb restore_database --really-do-it`** — rebuilds
  the database from the `metadata.opf` in each directory. Previous backup at
  `/books/metadata_pre_restore.db`. Loses saved searches, user categories,
  plugboards. Keeps title, author, tags, ISBN, publisher.

  ⚠️ **Empty OPF files abort the restore** — `restore_database` fails with
  `ValueError: Empty file: /books/Author/Book (ID)/metadata.opf` and stops
  processing. The restore still completes (it ignores the problematic directory), but
  that specific book is not restored. **Identify and remove** the empty
  OPFs before running:
  ```bash
  find /books -name metadata.opf -empty 2>/dev/null
  # Remove the empty ones (or create a minimal OPF) and run again
  ```
  In a 200+ book restore, 1-2 empty OPFs is normal (e.g. Gabriel Garcia
  Marquez in badly copied libraries). The restore of the rest proceeds.

  ⚠️ **Post-restore: `metadata.db` ends up as root:root** — `restore_database`
  creates `metadata.db` as `root:root`, but Calibre Web runs as `abc`
  (UID 1000). Calibre Web starts, the UI appears, but **no book is
  displayed** because the process cannot write to the database. The log shows:
  `apsw.ReadOnlyError: attempt to write a readonly database`.
  
  **Immediate fix:**
  ```bash
  docker exec calibre-web chown abc:abc /books/metadata.db
  docker restart calibre-web
  ```
  
  ⚠️ **ReadOnlyError is TRANSIENT after restore** — even with correct
  permissions, Calibre Web may emit `apsw.ReadOnlyError` in the first
  2-3 minutes after the restore. This happens because `restore_database`
  finishes while Calibre-Web internal processes (Metadata embedder,
  cover checkers) are still initializing the database in the new format. The error
  goes away on its own in ~2 minutes and requires no action. Check whether it persists after
  5 minutes; if so, apply the `chown` above.

  ⚠️ **Post-restore: the Calibre Web UI may be empty** — the `app.db` of
  Calibre Web stores `config_calibre_directory` in the `settings` table, which
  may point to the wrong path after the restore. Fix it with:
  ```sql
  docker exec calibre-web sqlite3 /config/app.db \\
    "UPDATE settings SET config_calibre_directory = '/books';"
  ```
  Then restart the container. The books are in the database (`calibredb list`
  works), but the UI does not show them until the path is correct.

- **Safe workflow for applying covers**:
  1. Download the image to `/tmp/cover_ID.jpg` (Google Books or Open Library)
  2. Copy it into the container: `docker cp`
  3. Apply via calibredb: `--field cover:/tmp/cover_ID.jpg`
  4. **VERIFY**: `ls -la "cover.jpg"` in the book directory
  5. Run `embed_metadata` to propagate it to the EPUB/MOBI files
- **Write-lock**: `calibredb` takes a write-lock on `metadata.db`. Do not write
  while Calibre-Web is performing operations on the database. The MCP does not have
  this problem (it uses HTTP routes).
- **UNIQUE constraint on books_tags_link**: when migrating duplicate tags via
  SQLite, DELETE the existing links BEFORE the UPDATE:
  ```sql
  DELETE FROM books_tags_link WHERE tag = <wrong_id> AND book IN 
    (SELECT book FROM books_tags_link WHERE tag = <right_id>);
  UPDATE books_tags_link SET tag = <right_id> WHERE tag = <wrong_id>;
  DELETE FROM tags WHERE id = <wrong_id>;
  ```
- **`--field authors:` may fail with a UNIQUE constraint** — when the target
  author already exists in the `authors` table, calibredb tries to create a duplicate and
  fails. Fix: use SQLite to update the link:
  ```sql\n  -- The author already exists (e.g. Stephen King = author_id 2)\n  UPDATE books_authors_link SET author = 2 WHERE book = 848;\n  -- author_sort needs calibredb (it fires the title_sort trigger)\n  -- calibredb set_metadata 848 --field authors:\"Stephen King\"
  ```
  For a new author, INSERT into `authors` first, then update the link.
- **Merging duplicate authors** — when the same author exists with variations
  (e.g. `Edgar Alan Poe` + `Edgar Allan Poe`; `Fiodor Dostoievski` + `Dostoievski`):
  ```sql
  -- BEFORE moving, remove existing UNIQUE (book, author) conflicts
  -- If the book is already linked to the correct author, the UPDATE would fail
  DELETE FROM books_authors_link
  WHERE author = <wrong_author_id>
    AND book IN (SELECT book FROM books_authors_link WHERE author = <right_author_id>);
  
  -- 1. Move books from the duplicate author to the correct one
  UPDATE books_authors_link SET author = <right_author_id> WHERE author = <wrong_author_id>;
  
  -- 2. Delete the duplicate author (only works if no links are left)
  DELETE FROM authors WHERE id = <wrong_author_id>;
  ```
  ⚠️ Without the prior `DELETE`, the `UPDATE` fails with `UNIQUE constraint failed:
  books_authors_link.book, books_authors_link.author` if the book is already
  linked to the correct author. Do it via container stop/start to avoid
  the write-lock, or run it with the container active (WAL mode allows concurrent reads).
- **`--field isbn:` does not exist** — calibredb has no native flag for ISBN.
  Use SQLite directly:
  ```sql
  INSERT OR REPLACE INTO identifiers (book, type, val)
  VALUES (<id>, 'isbn', '<isbn_value>');
  ```
  The `scripts/gbooks-cover-fix.py` script already implements this via
  `apply_metadata()` — do not try `--field isbn:` in manual commands.

### ⚡ Google Books 503 and 429 — Rate Limit Tuning

The Google Books API returns rate limit errors in two distinct forms:

| Code | Meaning | Action |
|:-------|:------------|:-----|
| **503** | Service Unavailable — server overloaded | Retry with 7s/12s backoff, it works |
| **429** | Too Many Requests — per-user quota exceeded | Retry with heavy 10s/20s backoff, or wait minutes/hours |
| **403** | Forbidden — daily quota exhausted | Stop and try the next day |

The script was tuned to:

- **1 worker** instead of 2 (2 workers caused 503s in a row)
- **2.5s delay** between calls (1.5s was insufficient)
- **503 retry** — 7s/12s backoff
- **429 retry** — 10s/20s backoff (slower response)
- **403** — aborts immediately (retrying is pointless)

**Symptom:** if the script is getting 503 on +50% of calls, reduce workers
and increase the delay. If it is getting 429, increase the delay and/or wait a few minutes.

**429 retry script:** `scripts/gbooks-429-retry.py` — processes only IDs
that received 429 in the previous run, without burning quota on the already-resolved ones.

### ⏱️ Long script — use background mode

The full enrichment (400+ books) takes **~30 minutes**. The foreground
timeout max is 600s. Always launch with `background=True,
notify_on_complete=True` for batch enrichment scripts.

### Real result of one run

440 books processed via a remote SSH script:
- **48 ISBNs** applied (11%)
- **42 covers** applied (10%)
- **62 with no result** in the API (14%) — obscure/BR books not registered
- **310 503 failures** (70%) — server overloaded

**Lessons:**
- 503 is the main bottleneck, not 429
- Retry with exponential backoff beats a fixed delay
- Try at a lower-load time (early morning)
- BR/national books have low coverage in Google Books
- 70% failure from 503 means quota was not the problem — it was endpoint instability

📖 See `references/google-books-remote-ssh.md` for the full remote enrichment workflow via SSH with vault-resolver.

### ⚠️ SQLite trigger: `UPDATE books` fails with `no such function: title_sort`

When you try to update **the `books` table directly** via the `sqlite3` CLI:

```sql
UPDATE books SET author_sort = 'Asimov, Isaac' WHERE id = 770;
```

The `books_update_trg` (AFTER UPDATE trigger) fires and tries to call
`title_sort(NEW.title)` — a **Calibre custom function** registered
in the `calibredb`/Calibre-Web Python process, **not available in the
SQLite CLI**. Result: `Error: in prepare, no such function: title_sort`.

**Symptom:** any `UPDATE books SET ...` straight through the `sqlite3` CLI fails,
even if the query looks valid. The trigger is:

```sql
CREATE TRIGGER books_update_trg
    AFTER UPDATE ON books
    BEGIN
        UPDATE books SET sort=title_sort(NEW.title)
        WHERE id=NEW.id AND OLD.title <> NEW.title;
    END;
```

**Fix:** Do not use direct SQL on the `books` table for metadata that
fires triggers (title, author_sort, path). Use `calibredb set_metadata`:

```bash
# ✅ Works — calls the full Python context with title_sort()
DOCKER_HOST=unix:///run/docker.sock docker exec calibre-web \
  calibredb set_metadata --with-library=/books/ 770 \
  --field authors:"Isaac Asimov"
```

**What does NOT fail via direct SQL:**
- `books_authors_link` (INSERT/UPDATE/DELETE) — no triggers
- `books_tags_link` (INSERT/UPDATE/DELETE) — no triggers  
- `identifiers` (INSERT/REPLACE) — no triggers
- `tags`, `authors` — auxiliary tables, no problematic triggers
- `comments` — no triggers

**What FAILS via direct SQL:**
- `UPDATE books SET title = ...` — fires the trigger
- `UPDATE books SET author_sort = ...` — fires the trigger (via sort update)
- `UPDATE books SET path = ...` — no direct trigger, but not recommended

**Workaround if you REALLY need SQL:** Stop the container, temporarily disable the
trigger (not recommended), or use Python with the Calibre library
in the correct context.

### 🛠️ SQLite Escape Hatch — When calibredb cannot write

When Calibre-Web is running and keeps `metadata.db` locked, or when
calibredb does not support the desired field (e.g. ISBN), write directly to
SQLite.

**Problem**: `docker exec calibre-web sqlite3 /books/metadata.db` also
fails with `database is locked (5)` if Calibre-Web has the database
open.

**Fix — container stop/start with timing**:

```bash
# 1. Stop Calibre-Web (releases the lock)
docker -H unix:///var/run/docker.sock stop calibre-web
sleep 2

# 2. Bring it back up (container running, but Calibre-Web hasn't opened the DB yet)
docker -H unix:///var/run/docker.sock start calibre-web
sleep 2   # gives the container time to come up but before the app grabs the lock

# 3. Run SQLite quickly (~2-3s window before Calibre-Web locks it)
docker -H unix:///var/run/docker.sock exec calibre-web sh -c "
sqlite3 /books/metadata.db << 'SQL'
-- Your queries here
UPDATE books_authors_link SET author = 2 WHERE book = 848;
UPDATE books SET author_sort = 'King, Stephen' WHERE id = 848;
-- ⚠️ This FAILS: books_update_trg calls title_sort(), which doesn't exist in the CLI
-- Use calibredb set_metadata --field authors: instead
"
```

⚠️ **Timing**: after `start`, you have ~2-3s before Calibre-Web locks
the database. If it fails with `database is locked`, repeat the stop/start/exec cycle.

**Common operations via SQLite**:

```sql
-- Change a book's author (when the target author already exists)
UPDATE books_authors_link SET author = <target_author_id> WHERE book = <book_id>;
-- ⚠️ author_sort in the books table requires calibredb (title_sort trigger)
-- Use: calibredb set_metadata <id> --field authors:\"Author Name\"

-- Create a new author and link it
INSERT OR IGNORE INTO authors (name, sort) VALUES ('Author Name', 'Last, First');
UPDATE books_authors_link SET author = (SELECT id FROM authors WHERE name = 'Author Name') WHERE book = <book_id>;

-- Set ISBN
INSERT OR REPLACE INTO identifiers (book, type, val) VALUES (<book_id>, 'isbn', '9781234567890');

-- Remove junk tags from a book
DELETE FROM books_tags_link WHERE book = <book_id>;

-- View the table structure
PRAGMA table_info(books);
PRAGMA table_info(authors);
PRAGMA table_info(books_authors_link);
PRAGMA table_info(identifiers);
PRAGMA table_info(tags);
PRAGMA table_info(books_tags_link);
-- ⚠️ Do NOT use UPDATE books SET author_sort via direct SQL — it fails on title_sort()
```

#### ⚠️ `calibredb add` CREATES new folders — the old ones are NOT reused

Critical point when importing hundreds of books: `calibredb add` **does not import**
books into the existing folders. It **creates new standardized folders**
in the `Author/Book (NEW_ID)/` format, copies the book's files there,
and **the old folders stay on disk** as orphans (IDs that are not
in the DB).

**Real consequence**: after importing 495 folders, the DB gained 126 new books
but the disk had 1,405 folders — the 495 old ones + 126 new + pre-existing
duplicates. ~35% of the space was junk.

**Golden rule**: after every batch `calibredb add`, ALWAYS run an
orphan-folder cleanup comparing DB IDs vs folder IDs on disk
(see `skill_view(name='calibre-integration', file_path='references/post-rsync-import.md')`, Step 5).

### 📥 Ingesting a standalone book (derived edition)

When **a single** file arrives ready to enter the library (translated edition,
rebuilt EPUB, converted PDF), the order is: `add` → metadata (title **with
subtitle**, comments in HTML, tags, language) → **read the `path` from the DB after
the metadata** → `chown -R abc:abc` → verify via `metadata.db` + log.

Three rules that cost rework when ignored:

- **`calibredb add` runs as root** and creates the directory as `root:root`; `abc` can only
  read the file, it cannot write the conversion output. `chown` is the **last** step —
  every title change renames the directory and hands ownership back to root.
- **A `calibredb` newer than the library upgrades the schema** on the first
  command (`Upgrading database to version N`). Afterwards, confirm that Calibre-Web
  keeps serving: `302` at the root, `PRAGMA user_version`, no new traceback.
- **`set_metadata` writes to the DB, NOT to `metadata.opf`**: the directory's OPF
  keeps the old value, and a future `restore_database` reimports the junk you
  just fixed. **Fix the existing OPF instead of rewriting it from
  scratch** (regex on `dc:date`/`dc:description`, `html.escape(..., quote=False)`),
  preserving `uuid` and `calibre:timestamp`; and, when the file comes from a scan
  (title = the `.doc` name, author = whoever scanned it), also write **inside** the
  PDF with `ebook-meta` — and then update `data.uncompressed_size`, which changes
  along with the file.
- **A second format for the same book is `calibredb add_format <ID> <file>`**,
  never a second `add` (which would create a duplicate record). `add_format` renames
  it to `Title - Author.<ext>` in the record's directory, and the ID's metadata then
  applies to both — check every `data` row against the size of the local
  file. And `pubdate` comes out of `add` as `0101-01-01`: fix it with
  `--field pubdate:YYYY-MM-DD`, because `UPDATE books` via `sqlite3` hits the
  `title_sort` trigger.
- **The directory name belongs to Calibre**: it ascii-fies the author
  (`Julio Cortázar` → `Julio Cortazar/`) and recreates the path on every
  `set_metadata`. Do not rename an accented folder to "fix" it — consolidate the
  other books into the directory the DB returns.
- **Verify via the DB, not via login**: `has_cover`, `data.uncompressed_size`,
  the size of `cover.jpg`, and the log tracebacks **with a timestamp** (an old log
  accumulates errors from months ago). A rejected OPDS password is a login problem, not
  a book problem — do not sit there guessing credentials.

Full recipe: `skill_view(name='calibre-integration', file_path='references/single-book-ingest.md')`.

### ⚠️ PermissionError in Convert Tasks — The Real Cause Is Not the File

When the user tries to **convert format** (e.g. MOBI → EPUB) via the Calibre-Web UI
and the log shows:

```
ERROR {convert.py:217} Calibre failed with error: PermissionError: [Errno 13] Permission denied: '/books/Author/Book (ID)/Book.epub'
```

**The cause is NOT the file's permissions** (it is 644, world-readable).
The cause is that the book's **directory** is owned by `root:root`:

```
drwxr-xr-x 1 root root      0 Jul 18 00:19 .      ← root owned!
-rw-r--r-- 1 root root 192321 Jul 18 00:19 book.mobi
```

The `abc` process (UID 1000, which runs Calibre-Web) can **read** the source
file (644), but **cannot CREATE** the output file (the converted EPUB)
in the directory because it has `755` permissions — only the owner (`root`) can write
inside it.

**This happens when `calibredb add` imports books:** the command runs as
`root` inside the container and creates the directories with owner `root:root`.

#### Symptoms in the Log

Calibre-Web log file: `/config/calibre-web.log` inside the container.

```
# PermissionError on conversion
ERROR {convert.py:217} Calibre failed with error: PermissionError: [Errno 13] Permission denied: '/books/...'

# Ghosts in the database (record with no physical file)
ERROR {helper.py:195} Cannot find book entry 1636

# Metadata backup fails
ERROR {metadata_backup.py:82} Book 382 not found in database

# Login failed (wrong password)
 WARN {web.py:1457} Login failed for user "admin"
```

#### Fix — Correcting the Ownership

```bash
docker exec calibre-web chown -R abc:abc /books/
```

This fixes every directory at once. After the `chown`, the conversion
works because `abc` can write the converted files inside the
book's directory.

#### 🔍 SMTP Mail — "Authentication unsuccessful, basic authentication is disabled"

If the log shows:

```
ERROR {mail.py:179} (535, b'5.7.139 Authentication unsuccessful, basic authentication
is disabled. [CP4P284CA0051.BRAP284.PROD.OUTLOOK.COM ...]')
```

Outlook/Hotmail has disabled basic authentication (Basic Auth). Solution:
- Use an **app password** (App Password) instead of the account's normal password
- Or migrate to OAuth2 (if Calibre-Web supports it — check the version)
- Or configure an alternative SMTP relay (SendGrid, Mailgun, etc.)

The Outlook app password is a 16-character password generated at
`account.microsoft.com/security` → App passwords.

#### 🔍 Quick Investigation

To confirm whether this is the problem:

```bash
# Check the owner of a book directory
docker exec calibre-web stat -c '%a %U:%G %n' '/books/Author/Book (ID)/'
# → 755 root:root = PROBLEM
# → 775 abc:abc    = OK

# Check whether Calibre-Web runs as abc
docker exec calibre-web ps aux | grep cps.py | grep -v grep
# → abc  python3 /app/calibre-web/cps.py  ← confirms it
```

### 🔬 ISBN lives in the `identifiers` table, not in `books`

The `books` table **has no `isbn` column**. ISBNs live in the
`identifiers` table with `type='isbn'`:

```sql
-- Count books with an ISBN
SELECT COUNT(DISTINCT book) FROM identifiers WHERE type = 'isbn';

-- Look up a book's ISBN
SELECT val FROM identifiers WHERE book = <id> AND type = 'isbn';

-- Set ISBN
INSERT OR REPLACE INTO identifiers (book, type, val)
VALUES (<id>, 'isbn', '9781234567890');
```

**Never try `SELECT isbn FROM books`** — the column does not exist, and the error
`no such column: isbn` is the symptom. The `gbooks-cover-fix.py` script already
implements this correctly via `INSERT OR REPLACE INTO identifiers`.

### 📡 Remote Operations via SSH

When Calibre Web runs on a remote server (the common case), run
operations over SSH with the key from the vault:

```bash
# 1. Restore the SSH key (vault-resolver directly)
echo '{"ids":["ssh-id-rsa"]}' | vault-resolver resolve 2>/dev/null | \
  python3 -c "import sys,json; print(json.load(sys.stdin)['values'].get('ssh-id-rsa',''))" \
  > /tmp/ssh-vault-key
chmod 600 /tmp/ssh-vault-key

# 2. One-off commands — use -F /dev/null if the profile has a hardcoded IdentityFile
ssh -F /dev/null -i /tmp/ssh-vault-key <user>@<IP> \
  "docker exec calibre-web sqlite3 /books/metadata.db 'SELECT COUNT(*) FROM books'"

# 3. Long scripts (import, cleanup) — copy + nohup
scp -F /dev/null -i /tmp/ssh-vault-key script.py <user>@<IP>:/tmp/
ssh -F /dev/null -i /tmp/ssh-vault-key <user>@<IP> \
  "nohup python3 /tmp/script.py > /tmp/script.log 2>&1 &"

# 4. Monitor
ssh -F /dev/null -i /tmp/ssh-vault-key <user>@<IP> "cat /tmp/script.log"

# 5. Clean up the key
rm -f /tmp/ssh-vault-*
```

#### ⚠️ IdentityFile Hardcoded in the Profile

The profile's `~/.ssh/config` may have a fixed `IdentityFile` pointing to
`~/.ssh/id_rsa` — even if you pass
`-i /outro/caminho`, SSH prioritizes the config and tries the hardcoded path:

```
$ ssh -G user@host | grep identityfile
identityfile ~/.ssh/id_rsa
```

**Solution:** always use `-F /dev/null` to ignore the profile's config:

```bash
ssh -F /dev/null -i /tmp/minha-chave user@host "comando"
```

This makes SSH use only the default settings, ignoring any
fixed `IdentityFile`, `Include`, or blocking `Host *` from the profile.

📖 See `skill_view(name='calibre-integration', file_path='references/post-rsync-import.md')`
for the complete post-sync import workflow over SSH.

## 🔍 Integrity Audit — Books with No File

A common finding in Calibre libraries is the existence of **metadata
records with no ebook format at all** — books that exist in the DB
but have no EPUB, MOBI, PDF, or any other physical file. In one
real examination, **65% of the collection** (528 of 808 books) was metadata-only.

**Detect via SQLite**:

```sql
-- Total books with no format at all
SELECT COUNT(*) FROM books WHERE id NOT IN (SELECT DISTINCT book FROM data);

-- Examples (IDs + titles)
SELECT id, title FROM books WHERE id NOT IN (SELECT DISTINCT book FROM data) LIMIT 10;

-- Format distribution (how many books have each format)
SELECT format, COUNT(DISTINCT book) AS books
FROM data GROUP BY format ORDER BY books DESC;
```

**Remove in batch** (after confirming they are metadata-only):

```bash
# Extract IDs and remove in batches of 50 (avoids an overly long command)
docker -H unix:///var/run/docker.sock exec calibre-web sh -c '
sqlite3 /books/metadata.db "SELECT id FROM books b WHERE (SELECT COUNT(*) FROM data WHERE data.book = b.id) = 0 ORDER BY id;" | tr "\n" " " | xargs -n 50 calibredb remove --library-path /books
'
```

**Detect via Python (`calibredb list --for-machine`)** :

```python
import json, sys
data = json.load(sys.stdin)
print(f'Total: {len(data)} books')

# Books with and without a format require complementary SQLite
# (calibredb --for-machine doesn't expose formats)
```

### 🔍 Integrity Audit — Author Sort

The `author_sort` (the name in brackets in `show_metadata`) may be
corrupted without the author name looking wrong. Real example:
`Stephen King [King, Stepehn]` (typo) or `Isaac Asimov [Eu, Robô]`
(sort swapped for the title). Check:

```bash
docker -H unix:///var/run/docker.sock exec calibre-web \
  calibredb show_metadata --library-path /books <ID> | grep "Author(s)"
```

Look for: typos in the sort, the book title where the author should be,
inconsistent formatting (with/without a space between initials, e.g.
`J.R.R. Tolkien` vs `J. R. R. Tolkien`).

### 🔄 Cross-Server Comparison — Finding New Books on Another Server

Workflow for comparing two Calibre libraries on different servers and
identifying which books exist only on the source server (candidates
for sync/import).

### Complete flow

```python
# 1. Get the reference library (Calibre Web)
ref = ssh + docker exec + sqlite3
# → dictionary {title_lower: author_sort}

# 2. Scan the source server (messy, pre-normalization)
# Via SSH or directly:
for author in os.listdir(base):
    for book in os.listdir(os.path.join(base, author)):
        # Read the OPF, extract title
        # Check whether it has a non-empty file
        # Compare against the reference dictionary

# 3. Books not found in the reference = candidates
new_books = [b for b in all_books if b['title'].lower() not in ref]
```

### Real case: 504 new books identified

| Server | Result |
|:---------|:----------|
| **Reference** (<host>) | 303 books (Calibre Web) |
| **Source** (<source-host>) | 767 clean books |
| **New** | **504** — highlights: 94 Stephen King, 20 Asimov, 16 Tolkien |

### ⚠️ Note on matching by title

- **Truncated titles** (e.g. `A Torre Negra Vol 3 - As Te...`) vs the full title
  in the OPF (`Microsoft Word - Stephen King - A Torre Negra Vol 3 - As Terras Devastadas.doc`)
  → use the **OPF title** (dc:title), not the directory name
- **Different authors** (e.g. `Gabao` vs `Stephen King` for Torre Negra) →
  pure title matching catches these cases; the merge resolves it
- **Accents/encoding** in the OPF may be HTML-escaped (`&amp;`, `\352`)
  → normalize: `title.replace('&amp;', '&')`

### Efficiency: batch collection

For servers with 800+ directories, do not make one SSH call per directory.
Collect all the data in a remote Python script and export it as JSON:

```bash
# On the remote server: scan everything and export
python3 -c "
import os, re, json
data = []
for author in os.listdir(base):
    for book in os.listdir(os.path.join(base, author)):
        # ... read OPF, collect metadata ...
        data.append({...})
print(json.dumps(data))
" > /tmp/books_remote.json
```

Then compare locally against the reference library — a single SSH call
instead of N calls per directory.

## 🔁 Post-Merge: Second Dedup Pass

After merging author directories (e.g. `J.R.R Tolkien` → `J. R. R. Tolkien`),
**new internal duplicates appear** — books that previously sat under different
authors and are now in the same directory:

```python
# Real example after merge:
# Before: J.R.R Tolkien/O Hobbit (115) + J. R. R. Tolkien/O Hobbit (397)
# After: both under J. R. R. Tolkien/

# Second pass: regroup by title within the same author directory
for title, copies in book_map.items():
    if len(copies) > 1:
        copies.sort(key=lambda x: x['total_size'], reverse=True)
        for remove in copies[1:]:
            shutil.rmtree(remove['path'])
```

In the real case, 34 additional duplicates were removed in the second
post-merge pass.

```bash
# Final cleanup statistics
# Phase 1: 579 ghosts + 99 internal dupes
# Phase 2: 20 author dir merges + 6 wrong-author moves
# Phase 3: +34 post-merge dupes
# Total: 1480 → 767 books (-48% reduction)
```

## 🗑️ Recovering from `.caltrash` — Calibre's Trash System

`calibredb remove` **without the `--permanent` flag** does not delete — it moves the
files to `.caltrash/b/` inside the library. It is a safety net that
can recover lost books.

### Diagnosis — what is in the trash?

```bash
# How many items in the trash?
ls /books/.caltrash/b/ | wc -l

# How many have real files (not just cover.jpg + metadata.opf)?
for d in /books/.caltrash/b/*/; do
  files=$(ls "$d" | grep -vcE '^(cover\.jpg|metadata\.opf|\.)$')
  [ "$files" -gt 0 ] && echo "$(basename $d): $files files"
done | wc -l
```

### Restoring books from the trash to the library

Proven workflow for restoring a batch of books from `.caltrash`:

```python
# 1. Move from trash to staging (as root, files belong to another user)
subprocess.run(['docker', 'exec', '-u', 'root', 'calibre-web',
  'cp', '-a', '/books/.caltrash/b/<ID>', '/books/_staging/'])

# 2. Add to Calibre
subprocess.run(['docker', 'exec', 'calibre-web',
  'calibredb', 'add', '/books/_staging/<ID>',
  '--with-library', '/books/', '--automerge', 'ignore'])

# 3. Clean up staging and trash
subprocess.run(['docker', 'exec', '-u', 'root', 'calibre-web',
  'rm', '-rf', '/books/_staging/<ID>', '/books/.caltrash/b/<ID>'])
```

### ⚠️ Pitfall: `calibredb add` can create ghost entries

When `calibredb add` cannot register the file (unrecognized format,
error during the copy), it **still creates a DB entry** with no
formats. Result: a "ghost" book that shows up in the list but has no
associated file (empty `data` table).

**Verification**:
```sql
SELECT b.id, b.title FROM books b
WHERE NOT EXISTS (SELECT 1 FROM data d WHERE d.book=b.id)
  AND b.id > <last_id_before_restore>;
```

**Fix**: remove the ghosts and check whether a good copy of the same
book exists — `calibredb add` often creates the pair
(good + ghost) when it finds files + OPF, registering two entries.

```bash
calibredb remove --library /books/ <id1> <id2> ...
```

## 🔁 Merging Author Directories — Variants of the Same Author

Non-normalized libraries often have the same author in
multiple directories with different names. Common patterns:

| Variant 1 | Variant 2 | Action |
|:-----------|:-----------|:-----|
| `StephenKing` | `Stepehn King` | Merge keeping the correct one |
| `George R. R. Martin` | `George R.R. Martin` | Merge |
| `J. R. R. Tolkien` | `J.R.R Tolkien` / `J.R.R. Tolkien` | Merge |
| `Arthur C. Clarke` | `Arthur C. Clark` | Merge (Clarke is correct) |
| `Millar, Mark` | `Mark Millar` | Merge keeping the `Last, First` format |

### Detecting author variants

Normalize names by removing spaces, dots, and commas to group them:

```python
author_lower = defaultdict(list)
for a in authors:
    key = a.lower().replace(' ', '').replace('.', '').replace(',', '')
    author_lower[key].append(a)
```

### Cross-author duplicates (same title under different authors)

When the same work appears under different authors (e.g. `_/As Ultimas
Quatro Coisas` e `Paul Hoffman/As Ultimas Quatro Coisas`), move it to
the correct author:

```python
for src_author, src_book, dest_author in book_moves:
    src_path = os.path.join(base, src_author, src_book)
    dest_path = os.path.join(base, dest_author, src_book)
    os.makedirs(os.path.join(base, dest_author), exist_ok=True)
    if not os.path.exists(dest_path):
        shutil.move(src_path, dest_path)
```

See `skill_view(name='calibre-integration', file_path='references/trash-recovery-and-merge.md')`
for the complete analysis + merge script from the real case.

## ⚠️⚠️⚠️ CRITICAL: Dedup by Normalized Title — Danger of Removing Series

**NEVER** use aggressive title normalization to detect duplicates.
The normalizer that strips subtitles (everything after `:`, `-`, `_`), punctuation,
articles, and accents **groups DIFFERENT books from the same series** as if
they were the same book.

### The disaster (real, 181 books wrongly removed)

An automatic dedup that used this normalizer:

```python
# 🚫 DO NOT DO THIS — it groups series as duplicates
def normalizar(t):
    t = t.lower()
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    t = re.sub(r"[:\-].*$", "", t)         # Removes subtitles!
    t = re.sub(r"[^\w\s]", "", t)           # Removes punctuation
    t = re.sub(r"^(o |a |the )", "", t)    # Removes articles
    return t[:80]
```

**What was wrongly grouped:**

| Group | Different books | Script action |
|:------|:-----------------|:--------------|
| **Torre Negra Vol 1-6** | O Pistoleiro, A Escolha dos Tres, Mago e Vidro, Lobos de Calla, Canção de Susannah | Removed 5, kept 1 |
| **Cronicas Saxonicas** | A Canção da Espada, O Cavaleiro da Morte, O Ultimo Reino, Os Senhores do Norte | Removed 3, kept 1 |
| **O Capital** | Volume 1, Volume 2 | Removed both, kept 1 |
| **Cronicas de Artur** | O Rei do Inverno, Excalibur | Removed 1 |
| **Senhor dos Aneis** | A Sociedade do Anel, O Retorno do Rei | Removed 1 |

**Classic symptom:** several books by the same author with titles that start
with the same word are grouped as duplicates. E.g. all the volumes
of Torre Negra are treated as identical after the subtitle is stripped.

### Safe dedup rules

1. **NEVER remove subtitles** — `:` separates title from subtitle, but
   `Torre Negra Vol 1: O Pistoleiro` and `Torre Negra Vol 2: A Escolha`
   are different books
2. **Compare the COMPLETE title** — without truncating at `:`, `-`, or `_`
3. **Require the same author** — similar titles by different authors are not
   duplicates
4. **Keep volume numbers** — `(1)` at the end of a title is a volume,
   not a duplicate
5. **Validate with a human** — before deleting, show the user the suspicious
   pairs and ask for confirmation. **Never delete automatically**

### Safe dedup flow

```python
# Safe approach: FULL title + same author
def safe_key(title, author):
    t = title.lower().strip()
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    # Removes only numbers in parentheses at the END (ID suffix)
    t = re.sub(r"\s*\(\d+\)\s*$", "", t)
    # Does NOT remove subtitles! Does NOT remove punctuation!
    a = author.lower().strip()
    return f"{t}|{a}"

# Group by key -> if more than 1, they are REAL duplicates
# Show the user before deleting
for key, items in groups.items():
    if len(items) >= 2:
        for lid, title, author in items:
            score = get_metadata_score(lid)
        # Confirm with the user before removing!
```

### Post-disaster recovery

If the dedup wrongly deleted folders and books from the DB:

1. **Check whether `.trash` still exists** — the script may have moved folders.
2. **Check whether Calibre's `.caltrash` has the files** — `calibredb remove` without `--permanent` moves them to `.caltrash/b/`.
3. **If the folders were deleted** (`rm -rf`), the only recovery is from an external backup.
4. **Restore from the source server** — copy the folders back and use `calibredb add`.
5. **After importing, do the cleanup** with safe criteria.

## 🔍 Duplicate Detection by Normalized Title

Besides SQLite detection, use normalization in Python via
`calibredb list --for-machine` to catch case, punctuation, and
accent variations:

```python
import json, re
from collections import Counter

data = json.load(sys.stdin)

def normalize(t):
    t = t.lower().strip()
    t = re.sub(r'[^a-z0-9\s]', '', t)
    t = re.sub(r'\s+', ' ', t).strip()
    return t

title_norm = Counter()
for b in data:
    title_norm[normalize(b['title'])] += 1

dups = {t: c for t, c in title_norm.items() if c > 1}
print(f'{len(dups)} possible duplicate groups:')
for t, c in sorted(dups.items(), key=lambda x: -x[1]):
    books = [b for b in data if normalize(b['title']) == t]
    for b in books:
        print(f'  ID {b["id"]:>3}: "{b["title"]}" — {b["authors"]}')
```

📖 See `references/sqlite-metadata-ops.md` for the complete schema and more recipes.

📖 See `references/audit-health-check.md` for the complete audit workflow: counts, duplicates (exact + normalized), ghosts (no format), empty files, missing ISBN/Tags, and author inconsistencies — with remote SSH and direct SQL support.

## Reading Books — Extracting Content and Producing a Summary

Complete workflow to **read a book's textual content** and generate a summary, tips, or analyses.

### Reading Flow

```
User: "Read book X and give me tips"
         │
         ▼
1. search_books(query="X")          ← finds the book ID
         │
         ▼
2. get_book_details(book_id=N)      ← confirms author, formats, path
         │
         ▼
3. calibredb export N               ← extracts the content as HTML
   ├── Works for: epub, mobi, azw3
   └── Output: one .html file with formatted plain text
         │
         ▼
4. read_file(exported_html)         ← reads the extracted content
         │
         ▼
5. Analyze the text, summarize,     ← produces tips, chapters, insights
   extract the top N tips
```

### Extraction Command (step 3)

```bash
# Exports the book BOOK-NAME (ID N) to HTML
docker exec calibre-web calibredb export <ID> \
  --to-dir /tmp/book_export \
  --single-sheet \
  --asciiize
```

| Flag | Effect |
|------|--------|
| `--to-dir` | Output directory (created automatically inside the container) |
| `--single-sheet` | Produces **a single HTML file** instead of one HTML per chapter |
| `--asciiize` | Converts Unicode characters to ASCII (ASCII art, avoids encoding issues) |

### Locating the exported file

The command exports inside the container. The file will be at:

```
/tmp/book_export/<ID>/<book-name>.html
```

To read it, use `docker exec` with `cat`:

```bash
docker exec calibre-web cat /tmp/book_export/129/Expressoes_Regulares.html
```

Or redirect it to a local file:

```bash
docker exec calibre-web cat /tmp/book_export/129/Expressoes_Regulares.html \
  > /tmp/book_read.html
```

### Navigating the extracted text

Technical books can have **hundreds of KB of HTML**. Strategies:

1. **Read the table of contents first** — search for `^#` or `<h[1-3]>` to see the structure
2. **Extract specific chapters** — if the table of contents shows "Chapter 7: Regular Expressions in Python", search directly for that excerpt
3. **Ask the agent** — the LLM can process the extracted HTML and pull out whatever is relevant; state the subject you want

### Example — "Read it and give me tips" workflow

```python
# Step 1: find the book
search_books(query="Regular Expressions")

# Step 2: confirm the details
get_book_details(book_id=129)

# Step 3: extract (via terminal)
terminal("""docker exec calibre-web calibredb export 129 \\
  --to-dir /tmp/book_export --single-sheet --asciiize""")

# Step 4: read the content (via terminal, grep for excerpts)
output = terminal("docker exec calibre-web find /tmp/book_export/129/ -name '*.html'")
html_path = output.strip()
terminal(f"docker exec calibre-web cat {html_path} > /tmp/book_read.html")
content = read_file("/tmp/book_read.html")  # or search by chapters

# Step 5: analyze — the LLM processes the text and extracts insights
```

### ⚠️ Cautions

- `calibredb export` **does not work with PDF** — only epub, mobi, azw3. For PDF, use tools such as `pdftotext`.
- Books with **DRM** cannot be exported — but Calibre-Web usually only imports DRM-free books.
- The exported HTML is **plain text formatted as HTML** — style tags, line breaks, but no images.
- Very large books (>1 MB of exported text) may require reading by chapter: look for chapter markers (`<h1>`, `Chap\w+ \d+`, `Capítulo \d+`) in the HTML.
- If `--single-sheet` does not exist in older calibredb versions (Calibre 9+ has it), remove the flag — it generates multiple HTML files, one per chapter.

## Multi-platform

This skill works on **Hermes Agent** and **OpenClaw** (and any POSIX environment).

### Hermes (default)

MCP tools loaded automatically via `mcp_servers`. Call them by name:

```python
search_books(query="Asimov", limit=5)
```

### OpenClaw

Two options:

**A) mcporter CLI** (recommended if installed):

```bash
mcporter call calibre-web.search_books query="Asimov" limit=5
mcporter call calibre-web.get_book_details book_id=129
mcporter call calibre-web.list_shelves
mcporter call calibre-web.add_book_to_shelf shelf_id=1 book_id=129
```

**B) Standalone script** (`scripts/calibre-cli.py`, zero dependencies):

```bash
# Connects directly to Calibre-Web's OPDS (no MCP needed)
python3 scripts/calibre-cli.py search "Asimov" --url http://calibre-web:8083
python3 scripts/calibre-cli.py details 129
python3 scripts/calibre-cli.py shelves
python3 scripts/calibre-cli.py shelf-contents 1
python3 scripts/calibre-cli.py export 129   # shows the calibredb command
```

Credentials are resolved in this order: CLI flags → env vars → `.env` → defaults (admin/<password>).

## Scripts in the workspace

```
scripts/
├── calibre-cli.py          ← Portable standalone (direct OPDS, Python stdlib)
├── calibre-mcp.py          ← MCP via JSON-RPC (HTTP POST to the sidecar; no SSE support)
├── gbooks-cover-fix.py     ← Google Books covers + ISBN (SQLite), 1 worker, 2.5s delay
├── gbooks-429-retry.py     ← 429 retry: only processes IDs that were rate-limited
└── gbooks-isbn-only.py     ← ISBN only (no cover), 3s delay, for post-coverage batches
```

### 📖 gbooks-cover-fix.py script

Main enrichment script via Google Books. Lessons learned:

- **ISBN**: `calibredb --field isbn:` DOES NOT EXIST. The script writes directly to SQLite
  (`INSERT OR REPLACE INTO identifiers`).
- **Covers**: `calibredb set_metadata --field cover:` sets `has_cover=1` but
  **does not guarantee** that `cover.jpg` was written to disk. ALWAYS verify after
  applying with `ls -la "/books/\$path/cover.jpg"`.
- **Rate limit**: 1 worker, 2.5s delay between calls. 503 retry 7s/12s,
  429 retry 10s/20s. 403 = daily quota exhausted, stop.
- **Short stories/anthologies**: Google Books often returns the wrong volume
  (the same cover for 6 different short stories, the same shared ISBN). Symptom:
  the same byte size for the cover + the same ISBN for books with different titles.
  In these cases, look up the cover of the **original anthology** on Open Library:
  ```bash
  # Search for the anthology that contains the short story
  openlibrary.org/search.json?q=ANTHOLOGY+TITLE+AUTHOR
  # Apply the anthology's cover to the individual short story
  ```
  Open Library's coverage for English-language anthologies is better than Google
  Books' for Brazilian editions.
- **Background**: long scripts (+400 books) take ~30min. Use
  `background=True, notify_on_complete=True`.

### 📖 gbooks-429-retry.py

Complementary script that **only processes IDs that received HTTP 429** in the
previous round. It does not burn quota by re-querying books that already returned
"no results". It keeps a fixed list of IDs to retry.

### calibredb (both platforms)

Write commands via `docker exec` work anywhere with access to the Docker host.

## Technical details (reference)

For direct calls via terminal or debugging, see the reference files
below. Organized by category:

- `skill_view(name='calibre-integration', file_path='references/post-rsync-import.md')` — Post-rsync import: ghost removal, batch add, post-cleanup

### 🔧 Metadata & SQLite Operations
- `skill_view(name='calibre-integration', file_path='references/sqlite-metadata-ops.md')` — Complete schema and SQLite recipes (escape hatch)
- `skill_view(name='calibre-integration', file_path='references/metadata-enrichment.md')` — Enrichment via Open Library, Google Books
- `skill_view(name='calibre-integration', file_path='references/metadata-enrichment-br-coverage.md')` — BR coverage
- `skill_view(name='calibre-integration', file_path='references/metadata-cleanup-workflow.md')` — Complete workflow: sanitization → authors → titles → tags → covers

### 🏷️ Tags
- `skill_view(name='calibre-integration', file_path='references/tag-application-workflow.md')` — Apply tags in batch, unify duplicates, mass tagging by author

### 🔁 Duplicates
- `skill_view(name='calibre-integration', file_path='references/duplicate-detection-recipe.md')` — Duplicate detection + ghost detection (has_cover with no file)
- `skill_view(name='calibre-integration', file_path='references/audit-health-check.md')` — Complete integrity report: metadata-only, formats, duplicates via normalized title, author sort

### 📖 Kavita
- `skill_view(name='calibre-integration', file_path='references/kavita-integration.md')` — Kavita + Calibre: sharing a directory, API, automatic scan, OPDS, settings

### 🖼️ Covers
- `skill_view(name='calibre-integration', file_path='references/cover-management.md')` — Searching for and applying covers
- `skill_view(name='calibre-integration', file_path='references/cover-audit.md')` — has_cover vs filesystem audit (detects the flag set with no real file)
- `skill_view(name='calibre-integration', file_path='references/google-books-vault-script.md')` — Google Books API + vault-resolver
- `skill_view(name='calibre-integration', file_path='references/hermes-redaction-and-remote-enrichment.md')` — Hermes redaction workaround: how API keys are masked in all output and how to do remote enrichment without copying the key
- `skill_view(name='calibre-integration', file_path='references/gbooks-cover-mismatch.md')` — Detection and correction of wrong covers (GB returns the wrong volume for short stories/anthologies)
- `skill_view(name='calibre-integration', file_path='references/pdf-text-extraction.md')` — Extract text from PDFs

### 🎧 Speechify / TTS
- `skill_view(name='calibre-integration', file_path='references/speechify-integration.md')` — Getting books from Calibre into Speechify: Google Drive sync, TTS API, URL import, etc.

### 📖 Reader Web
- `skill_view(name='calibre-integration', file_path='references/reader-formats.md')` — Formats supported for in-browser reading (EPUB, PDF, CBZ, CBR, DJVU, etc.)

### 🔌 Access to Calibre
- `skill_view(name='calibre-integration', file_path='references/remote-author-search.md')` — List the collection by author via remote SSH + filter false positives (fuzzy matching in `--search author:`)
- `skill_view(name='calibre-integration', file_path='references/opds-raw-access.md')` — OPDS fallback via curl
- `skill_view(name='calibre-integration', file_path='references/mcp-protocol-format.md')` — Detailed MCP protocol
- `skill_view(name='calibre-integration', file_path='references/mcp-sse-client-pattern.md')` — SSE client
- `skill_view(name='calibre-integration', file_path='references/docker-api-exec-pattern.md')` — Docker API fallback
- `skill_view(name='calibre-integration', file_path='references/background-exec-lifecycle.md')` — Long-running processes in the background
- `skill_view(name='calibre-integration', file_path='references/container-health-check.md')` — Container offline: diagnostics when calibre-web does not exist or does not respond

### 📦 File Downloads
- `skill_view(name='calibre-integration', file_path='references/file-retrieval-patterns.md')` — docker cp + HTTP download

### 📄 Report PDF Generation
- `skill_view(name='calibre-integration', file_path='references/report-pdf-generation.md')` — generate a list/metadata PDF (e.g. collection by author) with reportlab + uv venv, without global pip/pandoc

| Item | Value |
|------|-------|
| MCP endpoint (SSE) | `http://calibre-mcp:8085/sse` |
| Calibre-Web | `http://calibre-web:8083` |
| Content Server | `:8084` |
| OPDS auth | Basic Auth (CALIBRE_WEB_USER / CALIBRE_WEB_PASS) |
| HTML auth | Session cookie + CSRF token |
| Calibre CLI | `docker exec calibre-web calibredb` (calibre 9.11) |
| Library | 822 books in `/books/` (real path in the container; `--library-path /books`) |
