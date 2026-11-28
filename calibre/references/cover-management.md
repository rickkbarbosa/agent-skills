# Cover Management (Calibre)

> Searching for and applying covers to books in Calibre.

## Identifying books without a cover

```bash
calibredb search --with-library /books "cover:false"
```

This queries the `has_cover` field in SQLite (BOOL column in the `books` table).
The `books` table has a `has_cover` column with default 0.

```bash
# List IDs and names of books without a cover
calibredb list --with-library /books --search "cover:false" --for-machine
```

## Search covers via ISBN (most reliable)

If the book has an ISBN, Open Library has a direct and reliable endpoint:

```
https://covers.openlibrary.org/b/isbn/{isbn}-L.jpg    # Large (high resolution)
https://covers.openlibrary.org/b/isbn/{isbn}-M.jpg    # Medium
https://covers.openlibrary.org/b/isbn/{isbn}-S.jpg    # Small
```

**Advantage:** no search needed — the ISBN is the primary key.
Covers ~80% of international (English) ISBNs.
Lower coverage for Brazilian ISBNs (~40%).

```python
import urllib.request, os

def download_cover_by_isbn(isbn, dest_path):
    url = f"https://covers.openlibrary.org/b/isbn/{isbn}-L.jpg"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = r.read()
        if len(data) < 100:
            return None  # empty placeholder (OL returns a 1x1 image)
        with open(dest_path, "wb") as f:
            f.write(data)
        return dest_path
    except Exception:
        return None
```

**⚠️ Empty placeholder:** Open Library returns a 1x1 image (48 bytes)
when there is no cover. Check `len(data) > 100`.

## Search covers via Open Library API (search)

```python
url = f"https://openlibrary.org/search.json?q={urllib.parse.quote(query)}&limit=1"
req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
resp = urllib.request.urlopen(req, timeout=10)
data = json.loads(resp.read())

if data.get("numFound", 0) > 0:
    doc = data["docs"][0]
    cover_id = doc.get("cover_i")
    if cover_id:
        cover_url = f"https://covers.openlibrary.org/b/id/{cover_id}-L.jpg"
```

Coverage ~30% en, ~0% pt-BR.

## Search covers via Google Books API (with vault key)

**Most effective source for Brazilian editions.** The key is stored in
Vaultwarden as `google-books/apiKey`. Retrieve it like this:

```python
import subprocess, json
proc = subprocess.run(
    ["vault-resolver", "resolve"],
    input=json.dumps({"ids": ["google-books"]}).encode(),
    capture_output=True, timeout=20)
key = json.loads(proc.stdout.decode())["values"]["google-books"]
```

Or via env var in scripts in the container:
```bash
GOOGLE_BOOKS_KEY=$(echo '{"ids":["google-books"]}' \
  | vault-resolver resolve \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['values']['google-books'])")
```

**Real result (2026-07-13, 807 books):**
- **161 covers applied** via Google Books (including search by original title)
- **362 ISBNs enriched** (with direct SQLite, since `--field isbn:` does not work)
- **Rate limits encountered:** 503 (Service Unavailable) and 429 (Too Many Requests)
  - 503: occurs during spikes, the script retries automatically (3 attempts with backoff)
  - 429: Google rate limit, requires waiting ~1h or raising the delay to 3s+
  - 403 (quota exhausted): ~1000 queries/day on the free quota, daily reset
- **Stubborn books:** 2 without a cover (IDs 205, 269) — permanently ignored
  (certification material and cheat sheet, no coverage in Google Books)

```python
url = f"https://www.googleapis.com/books/v1/volumes?q=intitle:{q}+inauthor:{a}&maxResults=1&key={API_KEY}"

url = f"https://www.googleapis.com/books/v1/volumes?q=intitle:{q}+inauthor:{a}&maxResults=1&langRestrict=pt"
req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
resp = urllib.request.urlopen(req, timeout=10)
data = json.loads(resp.read())

if data.get("totalItems", 0) > 0:
    links = data["items"][0].get("volumeInfo", {}).get("imageLinks", {})
    if links.get("thumbnail"):
        cover_url = links["thumbnail"].replace("http:", "https:")
        cover_url = cover_url.replace("&zoom=1", "&zoom=2")
```

## Apply cover

### calibredb set_metadata --field cover (recommended)
```bash
# ⚠️ Do NOT use -c or --cover — those flags do not exist
# Correct:
calibredb set_metadata --with-library /books 12 --field cover:/tmp/cover.jpg
```

### Image integrity check
After downloading, validate that it is a real image:
```python
with open('/tmp/cover.jpg', 'rb') as f:
    h = f.read(4)
    if h[:2] == b'\xff\xd8':       # JPEG
        ok = True
    elif h[:4] == b'\x89PNG':      # PNG
        ok = True
    else:
        ok = False  # placeholder ou erro
```

### Direct copy (fallback)
```bash
sqlite3 /books/metadata.db "SELECT path FROM books WHERE id=12;"
cp /tmp/cover.jpg "/books/{path}/cover.jpg"
```

### Container restart (forces re-detection)
```bash
curl -s --unix-socket /var/run/docker.sock -X POST \
  "http://localhost/containers/calibre-web/restart?t=5"
```

### Container stop/start cycle (when calibredb fails with lock)

When Calibre-Web is running, `calibredb set_metadata --field cover:` emits
`"Another calibre program is running"` and may **fail silently** — the
cover is not applied even though no error is reported.

**Fix — stop/start cycle with timing:**

```bash
# 1. Stop the container
docker -H unix:///var/run/docker.sock stop calibre-web
sleep 1

# 2. Start it again
docker -H unix:///var/run/docker.sock start calibre-web
sleep 2   # wait for the container to be up but before Calibre-Web locks the DB

# 3. Copy the image and apply it
docker -H unix:///var/run/docker.sock cp /tmp/cover.jpg calibre-web:/tmp/cover.jpg
docker -H unix:///var/run/docker.sock exec calibre-web \
  calibredb set_metadata --library-path /books 848 --field cover:/tmp/cover.jpg
```

⚠️ The `sleep 2` is critical — enough time for the container to come up but before
Calibre-Web reopens the `metadata.db` with a write lock.

### HTTP 429 — Rate limiting

The Google Books free tier has aggressive rate limits. Symptoms:

- **HTTP 429**: "Too Many Requests" — even with a 1.5s delay, Google can
  block after ~200-300 consecutive calls. Solution: raise the delay to
  **3-4s** or wait ~1h for the rate limit to reset.
- **HTTP 503**: "Service Unavailable" — temporary spike. The script retries
  automatically (3 attempts with 3s, 5s, 7s backoff).
- **HTTP 403**: "Quota Exhausted" — daily quota of ~1000 queries exhausted.
  Only resolves the next day.

### Search by original title (translated books)

Books imported with a Portuguese title may not be found in Google
Books. In these cases, search by the **original title** in English:

| pt-BR title | Original title | Author |
|-------------|-----------------|-------|
| Montado na Bala | Riding the Bullet | Stephen King |
| Belas Adormecidas | Sleeping Beauties | Stephen King & Owen King |

The original-title cover is usually identical to the Brazilian edition (same
art), since Brazilian publishers often license the original art.

### Web interface (more reliable for small batches)

## Batch pipeline: ISBN + Cover together

Reference script at `scripts/bulk-google-books.py` on the host
(copied to the container's `/tmp/` via the Docker archive API).

Flow:
1. Lists books without ISBN via `calibredb list --search isbn:false`
2. Retrieves the Google Books key from the vault (`google-books/apiKey`)
3. Tries the Google Books API (with key) to extract ISBN and cover
4. If it finds an ISBN, generates the OPF and applies it via set_metadata
5. If the API returns cover_url, downloads and applies it via `--field cover:`
6. 4 parallel workers (~2s/book)

**Analogous script for covers of books WITH ISBN:**
`scripts/bulk-covers-by-isbn.py` — uses the Open Library covers API
by ISBN, more limited (~54/361 hits on Brazilian ISBNs).

## Source coverage

| Source | Coverage en | Coverage pt-BR | Speed | API Key? |
|-------|:-----------:|:--------------:|:----------:|:--------:|
| Open Library (search) | ~30% | ~0% | 0.3-2s | No |
| Open Library (ISBN covers) | ~80% | ~15% | 0.1s | No |
| Google Books (without key) | ~30% | ~0% | 1-3s | No (rate 100/day) |
| **Google Books (with vault key)** | **~80%** | **~50%** | 1-3s | **Yes — google-books/apiKey** |
| fetch-ebook-metadata | ~40% headless | ~5% headless | 15-30s | No |
| Calibre-Web UI | ~80% | ~60% | Manual | Session |

## Database structure

- `books` table: `has_cover` column (BOOL, default 0)
- Physical cover: `<book_dir>/cover.jpg`
