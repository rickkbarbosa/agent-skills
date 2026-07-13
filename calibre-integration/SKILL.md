---
name: calibre-integration
description: "Calibre Web integration via MCP + calibredb — search, audit, shelves, and metadata writing"
version: 1.8.0
tags: [calibre, mcp, calibredb, books, metadata]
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

> Operate Calibre Web via MCP (reads) and `calibredb` (metadata writes).

## ⚡ Note — MCP tools may or may not be loaded

**Try MCP tools first.** The 10 Calibre tools are loaded as native Hermes
tools via `mcp_servers` in `config.yaml`. If available:

❌ **Don't:** connect to SSE, do handshake, craft JSON-RPC
✅ **Do:** call `search_books(query="Asimov", limit=5)` directly

**If MCP didn't load** (tool `search_books` doesn't exist), don't insist —
fall back to OPDS directly. The MCP may fail to load due to hostname
resolution issues between containers in the same Docker network, even
though the sidecar itself is running.

## Prerequisites

- Docker Compose with Calibre Web + MCP Sidecar running
- `mcp_servers.calibre-web` configured in `config.yaml` of the Hermes profile
- `calibre-integration` skill loaded in the Hermes profile
- `docker exec` available for `calibredb` commands

### ⚠️ Docker socket access

The `docker` CLI requires access to the Docker daemon. If running inside a
container, ensure the Docker socket is mounted (`/var/run/docker.sock`) or
the Docker host is reachable via TCP.

## Hermes Configuration

In the profile's `config.yaml`:

```yaml
tools:
  mcp_servers:
    calibre-web:
      url: "http://calibre-mcp:8085/sse"

skills:
  - calibre-integration
```

## 🔁 Fallback: MCP not loaded — use OPDS via calibre-cli.py

When `search_books` and other MCP tools are not available, use the
standalone script `calibre-cli.py` which connects directly to the
Calibre Web OPDS (HTTP, Python stdlib only — no dependencies).

### Pre-check — is the MCP sidecar responding?

```bash
curl -s -m3 http://calibre-mcp:8085/ 2>&1
# → "Not Found" (404) = sidecar up but tools not loaded
# → "Name or service not known" = sidecar is down
```

### Search via OPDS

```bash
# Search books (10 results by default)
python3 scripts/calibre-cli.py \
  --url http://calibre-web:8083 \
  --user admin --password admin123 \
  search "Stephen King"

# Book details
python3 scripts/calibre-cli.py \
  --url http://calibre-web:8083 \
  --user admin --password admin123 \
  details 7520

# List shelves
python3 scripts/calibre-cli.py \
  --url http://calibre-web:8083 \
  --user admin --password admin123 \
  shelves
```

> **Note:** Container hostnames (`calibre-web`, `calibre-mcp`) resolve within
> the same Docker network. If they don't resolve from your environment, use
> the container IP or host IP instead.

### ⚠️ Known quirks

- **Explicit auth required** — OPDS uses Basic Auth. Default creds: `admin / admin123`.
- Credentials can come from: CLI flags → env vars → `.env` → defaults.
- The `calibre-cli.py` script is portable — no Hermes dependencies, Python stdlib only.

## Extracting Book Files (Physical Download)

When the user requests the actual book file (epub, pdf, mobi, etc.):

### Preferred format: PDF

PDF is preferred over MOBI for broader compatibility (Telegram, WhatsApp,
Discord). If the book is only available in MOBI/EPUB, convert with
`ebook-convert`:

```bash
docker exec calibre-web ebook-convert book.mobi /tmp/book.pdf
```

### 🔹 via `docker cp` (reliable fallback)

The Calibre-Web download HTTP routes (`/download/{id}/{format}/...`) may
return 404. The reliable method is copying directly from the container:

```bash
# 1. Find the file in the container
docker exec calibre-web find /books -name '*.epub' -o -name '*.pdf' 2>/dev/null

# 2. Copy to host
docker cp calibre-web:/books/Author/Title/book.epub /tmp/book.epub
```

### ⚠️ File structure quirks

- **Files may be in `/books/` root** next to `metadata.db`, not inside
  author/title subdirectories.
- **Author/title directories may be empty** (only `cover.jpg`) if books
  were imported non-standardly.
- **Always use `find` to locate** — don't trust the directory structure
  as the sole source.

### 🔹 via HTTP (Calibre-Web download)

If HTTP download works, the URL pattern is:

```
http://calibre-web:8083/download/{id}/{format}/{id}.{format}
http://calibre-web:8083/opds/download/{id}/{format}/
```

## Quick Check (is it working?)

```python
# If these tools exist, MCP is connected:
#   search_books, get_book_details, list_shelves, list_books_missing,
#   create_shelf, delete_shelf, add_book_to_shelf,
#   remove_book_from_shelf, set_shelf_public
#
# Test:
#   search_books(query="a", limit=3)
#   → should return 3 books from the library
```

## Decision Flow — MCP vs calibredb

```
User asks something about Calibre
         │
         ▼
┌── Operation involves WRITING metadata? ── Yes ──► calibredb (docker exec)
│   (tags, synopsis, title, import book)            │
│                                                    ▼
│                                              docker exec calibre-web \
│                                                calibredb set_metadata \
│                                                <id> --field tags:"..."
│
├── Operation involves READING metadata? ───────► MCP
│   (search, details, audit, shelves)           search_books, get_book_details,
│                                                list_shelves, list_books_missing,
│                                                create_shelf, add_book_to_shelf
│
└── Operation involves MANAGING shelves? ──────► MCP
    (create, delete, add/remove book)            create_shelf, add_book_to_shelf,
                                                 set_shelf_public, etc.
```

## Commands — MCP (native tools)

Call them by name directly:

### Search Books
```
search_books(query="author:Asimov", limit=5)
```
Search syntax: `title:`, `author:`, `tag:`, `series:`, or free text.

### Get Details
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
delete_shelf(shelf_id=1)      # doesn't delete books, only the grouping
```

### Audit
```
list_books_missing(field="cover")   # or "format", "tags"
```

## Commands — calibredb (via terminal)

Use `terminal` or `docker exec`:

```bash
# Write tags
docker exec calibre-web calibredb set_metadata 357 \
  --field tags:"fiction, science-fiction"

# Write synopsis
docker exec calibre-web calibredb set_metadata 357 \
  --field comments:"Updated synopsis"

# Update title
docker exec calibre-web calibredb set_metadata 357 \
  --field title:"Corrected Title"

# Import book
docker exec calibre-web calibredb add /books/file.epub \
  --author "Author" --title "Title" --tags "tag1, tag2"

# List collection (JSON)
docker exec calibre-web calibredb list --library-path /books --for-machine

# View current metadata
docker exec calibre-web calibredb show_metadata 357 --library-path /books

# Remove book
docker exec calibre-web calibredb remove --library-path /books 355 361 375
```

### ⚠️ calibredb pitfalls

- **`--library-path /books` is required for every command** — `calibredb` has
  no saved library path in a headless container. Without it you'll get
  `No saved library path`. Add it to **every** command: `list`, `show_metadata`,
  `set_metadata`, `remove`, `export`, etc.
- **`--for-machine` returns only `id`, `authors`, `title`** — no tags,
  formats, or cover. Use `show_metadata <id> --library-path /books` for the
  full record of a specific book.
- **"Another calibre program is running" — warning, not always an error.**
  `calibredb` emits this when Calibre-Web is active. Simple commands like
  `set_metadata --field tags:"..."` often work despite the warning.
- **Write-lock**: `calibredb` acquires a write-lock on `metadata.db`. Avoid
  concurrent writes with Calibre-Web. The MCP does not have this problem
  (uses HTTP routes).
- **`--field authors:` may fail with UNIQUE constraint** — if the target
  author already exists in the `authors` table, calibredb tries to create a
  duplicate. Solution: use SQLite directly to update the link:

  ```sql
  -- Author already exists (e.g., Stephen King = author_id 2)
  UPDATE books_authors_link SET author = 2 WHERE book = 848;
  UPDATE books SET author_sort = 'King, Stephen' WHERE id = 848;
  ```

  For a new author, INSERT into `authors` first, then update the link.

### 🛠️ SQLite Escape Hatch — When calibredb can't write

When Calibre-Web is running and holds a lock on `metadata.db`, or when
`calibredb` doesn't support the desired field (e.g., ISBN), write directly
to the SQLite database.

**Problem**: `docker exec calibre-web sqlite3 /books/metadata.db` fails with
`database is locked (5)` if Calibre-Web has the DB open.

**Solution — stop/start cycle with timing**:

```bash
# 1. Stop Calibre-Web (releases the lock)
docker stop calibre-web
sleep 2

# 2. Start again (container running, but Calibre-Web hasn't opened DB yet)
docker start calibre-web
sleep 2

# 3. Run SQLite in the window before Calibre-Web grabs the lock
docker exec calibre-web sh -c "
sqlite3 /books/metadata.db << 'SQL'
-- Your queries here
UPDATE books_authors_link SET author = 2 WHERE book = 848;
UPDATE books SET author_sort = 'King, Stephen' WHERE id = 848;
SQL
"
```

⚠️ **Timing**: after `start`, you have ~2-3s before Calibre-Web locks the DB.
If it fails with `database is locked`, repeat the stop/start/exec cycle.

**Common SQLite operations**:

```sql
-- Change book author (when target author already exists)
UPDATE books_authors_link SET author = <target_author_id> WHERE book = <book_id>;
UPDATE books SET author_sort = 'Last, First' WHERE id = <book_id>;

-- Create new author and associate
INSERT OR IGNORE INTO authors (name, sort) VALUES ('Author Name', 'Name, Author');
UPDATE books_authors_link SET author = (SELECT id FROM authors WHERE name = 'Author Name') WHERE book = <book_id>;
UPDATE books SET author_sort = 'Name, Author' WHERE id = <book_id>;

-- Set ISBN
INSERT OR REPLACE INTO identifiers (book, type, val) VALUES (<book_id>, 'isbn', '9781234567890');

-- Remove all tags from a book
DELETE FROM books_tags_link WHERE book = <book_id>;

-- View table schemas
PRAGMA table_info(books);
PRAGMA table_info(authors);
PRAGMA table_info(books_authors_link);
PRAGMA table_info(identifiers);
PRAGMA table_info(tags);
PRAGMA table_info(books_tags_link);
```

## Reading Books — Extract Content and Produce Summaries

Complete workflow to **read the textual content** of a book and generate
summaries, tips, or analysis.

### Reading Flow

```
User: "Read book X and give me tips"
         │
         ▼
1. search_books(query="X")          ← find the book ID
         │
         ▼
2. get_book_details(book_id=N)      ← confirm author, formats, path
         │
         ▼
3. calibredb export N               ← extract content as HTML
   ├── Works with: epub, mobi, azw3
   └── Output: a .html file with formatted plain text
         │
         ▼
4. read_file(exported_html)         ← read the extracted content
         │
         ▼
5. Analyze the text, summarize,     ← produce tips, chapters, insights
   extract top N tips
```

### Extraction Command (step 3)

```bash
# Export book NAME (ID N) to HTML
docker exec calibre-web calibredb export <ID> \
  --to-dir /tmp/book_export \
  --single-sheet \
  --asciiize
```

| Flag | Effect |
|------|--------|
| `--to-dir` | Output directory (created automatically inside container) |
| `--single-sheet` | Generates **one single HTML** instead of one HTML per chapter |
| `--asciiize` | Converts Unicode to ASCII (avoids encoding issues) |

### Locating the Exported File

The export goes inside the container. The file will be at:

```
/tmp/book_export/<ID>/<book-name>.html
```

To read it, use `docker exec`:

```bash
docker exec calibre-web cat /tmp/book_export/129/Book_Title.html
```

Or redirect to a local file:

```bash
docker exec calibre-web cat /tmp/book_export/129/Book_Title.html \
  > /tmp/book_read.html
```

### Navigating Extracted Text

Technical books can be **hundreds of KB of HTML**. Strategies:

1. **Read the index/table of contents first** — search for `^#` or `<h[1-3]>`
   to see the structure
2. **Extract specific chapters** — if the TOC shows "Chapter 7: Regular Expressions in Python", search directly for that section
3. **Ask the agent** — the LLM can process the extracted HTML and pull out
   what's relevant; tell it the desired subject

### Example — "Read and give me tips" workflow

```python
# Step 1: find the book
search_books(query="Regular Expressions")

# Step 2: confirm details
get_book_details(book_id=129)

# Step 3: extract (via terminal)
terminal("""docker exec calibre-web calibredb export 129 \\
  --to-dir /tmp/book_export --single-sheet --asciiize""")

# Step 4: read content (via terminal, grep for sections)
output = terminal("docker exec calibre-web find /tmp/book_export/129/ -name '*.html'")
html_path = output.strip()
terminal(f"docker exec calibre-web cat {html_path} > /tmp/book_read.html")
content = read_file("/tmp/book_read.html")

# Step 5: analyze — the LLM processes the text and extracts insights
```

### ⚠️ Caveats

- `calibredb export` **doesn't work with PDF** — only epub, mobi, azw3.
  For PDFs, use tools like `pdftotext`.
- **DRM-protected** books can't be exported — but Calibre-Web usually only
  imports DRM-free books.
- The exported HTML is **plain text formatted as HTML** — style tags, line
  breaks, but no images.
- Very large books (>1 MB exported text) may require reading by chapter:
  look for chapter markers (`<h1>`, `Chap\\w+ \\d+`, `Chapter \\d+`) in the HTML.
- If `--single-sheet` doesn't exist in older calibredb versions (Calibre 9+ has it),
  remove the flag — it will generate multiple HTML files, one per chapter.

## Multi-platform

This skill works on **Hermes Agent** and **OpenClaw** (and any POSIX environment).

### Hermes (default)

MCP tools loaded automatically via `mcp_servers`. Call by name:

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
# Connects directly to Calibre-Web OPDS (no MCP needed)
python3 scripts/calibre-cli.py search "Asimov" --url http://calibre-web:8083
python3 scripts/calibre-cli.py details 129
python3 scripts/calibre-cli.py shelves
python3 scripts/calibre-cli.py shelf-contents 1
python3 scripts/calibre-cli.py export 129   # shows calibredb command
```

Credentials resolved in order: CLI flags → env vars → `.env` → defaults (admin/admin123).

### Scripts in workspace

```
scripts/
├── calibre-cli.py    ← Portable standalone (OPDS direct, Python stdlib)
└── calibre-mcp.py    ← MCP via JSON-RPC (requires HTTP POST to sidecar; no SSE support)
```

### calibredb (both platforms)

Write commands via `docker exec` work anywhere with Docker host access.

## Technical Details (reference)

For direct terminal calls or debugging, see the reference files:
- `skill_view(name='calibre-integration', file_path='references/mcp-protocol-format.md')` — MCP protocol
- `skill_view(name='calibre-integration', file_path='references/pdf-text-extraction.md')` — extracting text from PDFs
- `skill_view(name='calibre-integration', file_path='references/opds-raw-access.md')` — OPDS fallback via curl when MCP is not loaded
- `skill_view(name='calibre-integration', file_path='references/file-retrieval-patterns.md')` — downloading files from the container (docker cp when HTTP fails)
- `skill_view(name='calibre-integration', file_path='references/sqlite-metadata-ops.md')` — direct SQLite on metadata.db (escape hatch when calibredb fails)

| Item | Value |
|------|-------|
| MCP endpoint (SSE) | `http://calibre-mcp:8085/sse` |
| Calibre-Web | `http://calibre-web:8083` |
| Content Server | `:8084` |
| OPDS auth | Basic Auth (`CALIBRE_WEB_USER` / `CALIBRE_WEB_PASS`) |
| HTML auth | Session cookie + CSRF token |
| Calibre CLI | `docker exec calibre-web calibredb` |
| Library path | `/books` (requires `--library-path /books` flag) |
