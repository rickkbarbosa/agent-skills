# Google Books API + Vault Script Pattern

Script to search covers and metadata via the Google Books API with a vault key.

## Canonical script

`scripts/gbooks-cover-fix.py` (in the skill dir) — searches covers + ISBN for books without
a cover or without an ISBN. Runs from outside the calibre-web container (uses `docker exec`).

## Architecture

```
vault-resolver resolve google-books/apiKey → chave em RAM (nunca em disco)
         │
         ▼
  Google Books API (/books/v1/volumes)
  query: intitle:{titulo}+inauthor:{autor}&langRestrict=pt
         │
         ├── imageLinks.thumbnail → download → validar bytes → docker cp → calibredb set_metadata --field cover:
         └── volumeInfo.industryIdentifiers → ISBN → SQLite INSERT OR REPLACE INTO identifiers
         └── volumeInfo.publisher → calibredb set_metadata --field publisher:
         └── volumeInfo.publishedDate → calibredb set_metadata --field pubdate:
```

## Parameters

| Parameter | Value | Reason |
|-----------|-------|--------|
| Workers | **1** | 2 workers cause serial 503s even with a delay. 1 worker is slower (~2.5s/book) but far more reliable |
| Delay | **2.5s** between calls | 1.5s was not enough — many 503 instances with 2 workers |
| 503 retry | 3 attempts, backoff **7s/12s** (not 3s/5s) | The Google Books API returns 503 aggressively; a longer backoff reduces retry chains |
| Timeout | 15s per request | pt-BR books often have no result |
| Estimated time | **~30 min for 400+ books** | 1 worker × 2.5s + 503 retries = ~4-5s per book on average |

## Pitfalls

### ⛔ User-Agent: Mozilla/5.0 gets 503

**Critical discovery (2026-07-12):** the Google Books API **blocks** any
User-Agent that looks like a browser (`Mozilla/5.0`, `Google-API-Python-Client`)
with HTTP **503 Service Unavailable**. The only User-Agent that works is
`curl/8.12.0` (or a similar command-line one).

**Symptom:** a search via Python `urllib.request` with `Mozilla/5.0` returns 503,
but the same URL in `curl` on the command line works perfectly.

**Fix:**
```python
req = urllib.request.Request(url, headers={
    "User-Agent": "curl/8.12.0"  # ❌ Do NOT use Mozilla/5.0
})
```

**Tested:** `curl/8.12.0` → ✅ 200 OK. `Mozilla/5.0` → ❌ 503.
`Google-API-Python-Client` → ❌ 503.

### ⛔ Double `?` in the URL — the key already has `?`

When BASE_URL already contains `?key=...`, the query parameter must NOT use
another `?` — use `&`:

```python
# ❌ WRONG: a second ? breaks the URL
url = f"https://www.googleapis.com/books/v1/volumes?key={key}?q=..."  

# ✅ CORRECT: & after ?key
url = f"{BASE_URL}&q={urllib.parse.quote(query)}&maxResults=3"
```

Where `BASE_URL = f"https://www.googleapis.com/books/v1/volumes?key={key}"`.

### ⛔ Search operators need URL-encoding

The `intitle:` and `inauthor:` operators work when URL-encoded
(`intitle%3A`), but can return 0 results when raw (`intitle:`).
Use `urllib.parse.quote(query)` on the whole query string.

### ⛔ Missing import: `urllib.parse`

`urllib.parse` is NOT imported together with `urllib.request` — it is a separate
submodule. Always import it explicitly:
```python
import urllib.parse  # required even with urllib.request already imported
```

### Vault key in the script
**NEVER** hardcode the key. Use vault-resolver resolve at runtime:
```python
proc = subprocess.run(
    ["vault-resolver", "resolve"],
    input=json.dumps({"ids": ["google-books/apiKey"]}).encode(),
    capture_output=True, timeout=20
)
result = json.loads(proc.stdout.decode())
API_KEY = result.get("values", {}).get("google-books/apiKey", "")
```
⚠️ vault-resolver runs ONLY inside the Hermes container (which has the
vault configuration). In cron jobs, ensure the `BW_*` env vars are
available.

### DOCKER_HOST in scripts that call docker exec
Scripts that run from inside the Hermes container need:
```python
env = os.environ.copy()
env["DOCKER_HOST"] = "unix:///var/run/docker.sock"
subprocess.run(["docker", "exec", "calibre-web", "calibredb", ...], env=env)
```
Without it, the error is: `lookup docker-socket-proxy: no such host`

### Realistic pt-BR coverage
Google Books covers ~15-20% of Brazilian books by title+author. Many
come back with no results. **Do not get frustrated** — the script is there to grab
whatever it can; the rest needs manual work (Skoob, publishers, the
Calibre-Web UI).

### Cover download — validate bytes
Google Books can return a placeholder or a thumbnail image. Always validate:
```python
if len(data) < 1000:
    descartar  # placeholder
if data[:2] not in (b'\xff\xd8',) and data[:4] not in (b'\x89PNG',):
    descartar  # unrecognized format
```

### Quota exhausted
Google Books free tier: ~1000 queries/day. The script detects HTTP 403 and sets
`quota_exhausted=True` to stop gracefully. Schedule large batches (>300
books) for different days or times.

### ⛔ 503 ≠ 403 ≠ 429 — different strategies:
| HTTP | Meaning | Action |
|------|------------|------|
| **503** | Temporary rate limiting | Retry with backoff (7s, then 12s) — 1 worker + 2.5s delay drastically reduces occurrences |
| **403** | Daily quota exhausted | Stop immediately — continuing only burns attempts |
| **429** | Too many requests (hourly rate limit) | Raise the delay to 3-4s between calls. If it persists, wait for the next day — the block is hourly, not volume-based. Sequential runs on the same day tend to hit 429 on the same books. |

### ⛔ Calibre Web write-lock — `set_metadata --field cover:` fails

The `calibredb set_metadata --field cover:` command can fail with:

```
Another calibre program such as calibre-server or the main calibre program is running.
```

This happens when Calibre-Web has `metadata.db` open. Solution in the script:

```python
def apply_cover(book_id, cover_path):
    stdout, stderr, rc = calibredb_cmd([...])
    if rc == 0:
        return True, stderr
    if "Another calibre program" in stderr:
        # Fallback: stop the container, apply, start it again
        subprocess.run(["docker", "stop", "calibre-web"])
        time.sleep(2)
        subprocess.run(["docker", "start", "calibre-web"])
        time.sleep(3)
        stdout2, stderr2, rc2 = calibredb_cmd([...])
        return rc2 == 0, stderr2
    return False, stderr
```

⚠️ Stop/start interrupts Calibre-Web for ~5s. Do not use it during active access hours.

### ⛔ Execution time — long scripts need background

The full enrichment script (400+ books) takes **~30 minutes** to run
(1 worker, 2.5s delay, plus 503 retries). The maximum foreground timeout is 600s
(10 min). **Always use background mode:**

```python
terminal(
    "python3 scripts/gbooks-cover-fix.py",
    background=True,
    notify_on_complete=True,
    timeout=1200  # 20 min
)
```

Or via shell:
```bash
nohup python3 gbooks-cover-fix.py > /tmp/gbooks-run.log 2>&1 &
```

Follow the progress in the log:
```bash
tail -f /tmp/gbooks-progress.log
```

### Alternative search by original title

Brazilian books may not be found with the translated title. Try the
**original title** in English. Real example: "Montado na Bala" (Stephen King)
only returned results with "Riding the Bullet".

### Ignore list — books with no solution

Some books will **never** have a cover/ISBN via Google Books (apostilas, cheat
sheets, certification material). Record it in OpenViking as a `pattern`:
```
Calibre: IDs 205 and 269 have no cover in public sources. Permanently ignored.
```
Check the ignore list before every run so you do not burn quota.

### ISBN does not work via --field isbn:

`calibredb set_metadata --field isbn:` does NOT exist. ISBN is stored in the
`identifiers` table, not as a Calibre metadata field. The command returns:
```
isbn is not a known field
```

**Solution:** write directly to SQLite:
```python
sql = f"INSERT OR REPLACE INTO identifiers (book, type, val) VALUES ({book_id}, 'isbn', '{isbn}');"
subprocess.run(["docker", "exec", "calibre-web", "sqlite3", "/books/metadata.db", sql],
               capture_output=True, timeout=15)
```

### docker cp followed by set_metadata
The downloaded cover goes to a TEMPORARY path on the host (`/tmp/cover_{id}.jpg`).
You must copy it into the container BEFORE calling `set_metadata --field cover:`:
```python
subprocess.run(["docker", "cp", host_path, f"calibre-web:{container_path}"])
# afterwards:
subprocess.run(["docker", "exec", "calibre-web", "calibredb", "set_metadata",
    str(book_id), "--field", f"cover:{container_path}"])
```
The path must be reachable INSIDE the container. `/tmp/` works.

## Post-execution check

```bash
DOCKER_HOST=unix:///var/run/docker.sock \
  docker exec calibre-web calibredb search --with-library /books "cover:false"

DOCKER_HOST=unix:///var/run/docker.sock \
  docker exec calibre-web calibredb search --with-library /books "isbn:false"
```

## Reference script

```bash
# Run manually (outside cron)
cd <skills-dir>/calibre/scripts
python3 gbooks-cover-fix.py 2>&1
```
