# Calibre Integration

Skill to operate a **Calibre-Web** library from an agent: search and read through
MCP/OPDS, write metadata with `calibredb`, audit covers and duplicates, import in
batch, clean ghosts and recover books from `.caltrash`.

- `SKILL.md` — the working document: decision flow, pitfalls, recovery recipes
- `references/` — 31 deep dives (SQLite ops, enrichment, covers, Kavita, PDF reports, remote SSH)
- `scripts/` — standalone tools that need only Python 3 stdlib

## What it covers

| Area | Highlights |
|---|---|
| Reading | native MCP tools (`search_books`, `get_book_details`, `list_shelves`) with OPDS fallback via `scripts/calibre-cli.py` |
| Writing | `calibredb set_metadata` (colon syntax, mandatory `--library-path`), `add`, `add_format`, `remove` |
| SQLite | what is safe to UPDATE directly, the `title_sort` trigger trap, ISBN in `identifiers` |
| Audits | metadata-only books, corrupted `author_sort`, missing or broken covers |
| Dedup | safe key (never strip subtitles), the series-destroying normalizer incident, post-merge second pass |
| Import | sequential `calibredb add`, ghost cleanup, orphan folders on disk vs IDs in the DB |
| Recovery | `.caltrash`, `restore_database`, container stop/start windows, run as the right user |
| Enrichment | Google Books (503/429 tuning), Open Library, ISBN/cover scripts |
| Remote | SSH workflows, vault-based key handling, long jobs in background |

## Requirements

- `python3` (3.10+) — scripts are stdlib only
- `docker` access to the host running Calibre-Web (local socket or TCP proxy)
- `sqlite3` inside the container (shipped by the Calibre-Web image)
- Optional: `curl`, `mcporter` (OpenClaw), `vault-resolver` on `PATH` for secret lookups

## Quick start

```bash
# search (standalone, OPDS, no MCP needed)
python3 scripts/calibre-cli.py --url http://<host>:8083 --user <user> --password <password> search "Asimov"

# metadata write
docker exec calibre-web calibredb set_metadata --library-path /books <id> --field tags:"Fiction, Sci-Fi"

# audit: books with no format at all
docker exec calibre-web sqlite3 /books/metadata.db \
  "SELECT COUNT(*) FROM books WHERE id NOT IN (SELECT DISTINCT book FROM data);"
```

## Configuration

Copy `.env.example` to `.env` and fill in the values; every script also accepts
CLI flags and environment variables. Nothing here ships a real credential.

## Related skills

- `casaos-library` — choosing the stack (Calibre-Web vs Kavita vs Komga vs ROMM)
- `media-content-pipeline` — translating a book end to end (EPUB → PDF)

## License

MIT
