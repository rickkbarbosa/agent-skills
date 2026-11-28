# Metadata Enrichment (fetch-ebook-metadata + Open Library + Google Books)

> Techniques to enrich book metadata in Calibre without a graphical interface.
> Realistic coverage for Portuguese libraries: **~15-30%** via automated APIs.

## Via fetch-ebook-metadata (native calibre)

Binary present at `/usr/bin/fetch-ebook-metadata` inside the calibre-web container.

### How it works
It uses Qt WebEngine to search Google Books + Amazon. In a headless container,
Qt WebEngine fails (no GPU/Vulkan) → only the `Google` plugin (direct HTTP) and
`Open Library` (direct HTTP) work.

### Important flags
| Flag | Function | Default |
|------|--------|---------|
| `-d N` / `--timeout N` | Timeout per book (s) | **30** |
| `-p NOME` / `--plugin NOME` | Specific plugin (repeatable) | All |
| `--opf CAMINHO` | Save the result as OPF | Text on screen |
| `-c CAMINHO` | Download the cover to the file | Does not download |

Plugins: `Google`, `Google Images`, `Amazon.com`, `Edelweiss`, `Open Library`.

### Real coverage per plugin (headless Docker)

| Plugin | Qt? | Headless? | pt-BR coverage | Speed |
|--------|:---:|:---------:|:----------------:|:----------:|
| Open Library | No | ✅ Yes | ~0% | Fast (1-2s) |
| Google | Yes* | ⚠️ Partial | ~10% | Slow (10-30s) |
| Amazon.com | Yes | ❌ Failure | N/A | Crash |
| Google Images | Yes | ❌ Failure | N/A | Crash |
| Edelweiss | Yes | ❌ Failure | N/A | Crash |

\* Google uses Qt WebEngine only for Amazon — the Google Books part of the plugin
uses direct HTTP and works, but can be slow.

### Applying
```bash
# 1. Save OPF (with increased timeout)
fetch-ebook-metadata -t "Titulo" -a "Autor" --opf /tmp/meta.opf -d 45

# 2. Apply to the book
calibredb set_metadata --with-library /books <id> /tmp/meta.opf
```

### Pitfalls
- **The default 30s timeout can be short** for Google Books. Raise it with `-d 45`.
- **`-p "Open Library"` alone finds ~0% of pt-BR books** — do not use it as the only source.
- **`fetch-ebook-metadata` without `-p` tries ALL plugins** — each plugin times out
  at 30s, totaling up to 150s per book. In batches of 122 books, that takes **hours**.
- **The container becomes unresponsive** during a parallel batch — slow Docker API exec.
- **Qt warnings** (`QRhiGles2: Failed...`, `QVulkanInstance: Failed...`) —
  harmless, redirect `2>/dev/null`.

## Via Open Library API (direct HTTP)

More stable alternative for headless. REST API without authentication.
**Best for English books. pt-BR coverage: ~0%.**

### Endpoint
```
GET https://openlibrary.org/search.json?q={title}+{author}&limit=3
```

### Python example
```python
import urllib.request, urllib.parse, json

def query_open_library(title, authors):
    q = f'intitle:"{title}"'
    if authors and authors not in ("Unknown", "Desconhecido", ""):
        first_author = authors.split(";")[0].split(",")[0].strip()
        q = f'{q} inauthor:"{first_author}"'

    url = f"https://openlibrary.org/search.json?q={urllib.parse.quote(q)}&limit=3"
    req = urllib.request.Request(url, headers={"User-Agent": "Calibre/1.0"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        data = json.loads(resp.read())

    if data.get("numFound", 0) == 0:
        return None

    for doc in data.get("docs", []):
        # Validation: title contains at least the first 10 chars of the original
        ol_title = doc.get("title", "").lower()
        if ol_title and (title.lower()[:10] in ol_title or ol_title[:10] in title.lower()):
            return {
                "publisher": doc.get("publisher", [None])[0],
                "pubdate": str(doc.get("first_publish_year") or ""),
                "isbn": (doc.get("isbn") or [None])[0],
            }
    return None
```

### Extractable fields
| Field | JSON path | calibredb --field |
|-------|-------------|-------------------|
| Publisher | `doc["publisher"][0]` | `publisher:Nome` |
| Year | `doc["first_publish_year"]` | `pubdate:2017-01-01` |
| ISBN | `doc["isbn"][0]` | `isbn:9788543810553` |

### Description (comments)
To get the synopsis, fetch the work:
```
GET https://openlibrary.org{doc["key"]}.json
```
Extract: `wdata["description"]["value"]` or `wdata["description"]`.

## Via Google Books API (direct HTTP)

Best alternative for Portuguese books. REST API without authentication for
limited queries (~100/day). pt-BR coverage: ~15%.

### Endpoint
```
GET https://www.googleapis.com/books/v1/volumes?q=intitle:{title}+inauthor:{author}&maxResults=3&langRestrict=pt
```

### Python example
```python
def query_google_books(title, authors):
    q = f'intitle:{title}'
    if authors and authors not in ("Unknown", "Desconhecido", ""):
        first_author = authors.split(";")[0].split(",")[0].strip()
        q = f'{q}+inauthor:{first_author}'

    url = f"https://www.googleapis.com/books/v1/volumes?q={urllib.parse.quote(q)}&maxResults=3&langRestrict=pt"
    req = urllib.request.Request(url, headers={"User-Agent": "Calibre/1.0"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        data = json.loads(resp.read())

    if not data.get("totalItems", 0):
        return None

    for item in data.get("items", []):
        info = item.get("volumeInfo", {})
        ol_title = info.get("title", "").lower()
        if ol_title and (title.lower()[:10] in ol_title or ol_title[:10] in title.lower()):
            isbn = None
            for idf in info.get("industryIdentifiers", []):
                if idf.get("type") in ("ISBN_13", "ISBN_10"):
                    isbn = idf.get("identifier")
                    break
            pubdate = info.get("publishedDate")
            return {
                "publisher": info.get("publisher"),
                "pubdate": pubdate[:4] if pubdate else None,
                "isbn": isbn,
            }
    return None
```

### Returned fields
| Field | Path | Format |
|-------|------|---------|
| Publisher | `volumeInfo.publisher` | String |
| Year | `volumeInfo.publishedDate` | `2017`, `2017-03`, `2017-03-15` |
| ISBN | `volumeInfo.industryIdentifiers[].identifier` | ISBN-13 or ISBN-10 |

## OPF generation and application

When the data is found via the API, you need to generate an OPF file and
apply it with `calibredb set_metadata`:

```python
from xml.sax.saxutils import escape

def make_opf(title, authors, book_id, publisher, pubdate, isbn):
    safe_title = escape(title)
    safe_authors = escape(authors)
    safe_pub = escape(publisher) if publisher else ""
    safe_isbn = escape(isbn) if isbn else ""

    opf = f'''<?xml version='1.0' encoding='utf-8'?>
<package xmlns="http://www.idpf.org/2007/opf" unique-identifier="bookid" version="2.0">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:opf="http://www.idpf.org/2007/opf">
    <dc:title>{safe_title}</dc:title>
    <dc:creator opf:role="aut">{safe_authors}</dc:creator>
    <dc:identifier id="bookid">{book_id}</dc:identifier>'''
    if safe_pub:
        opf += f'\n    <dc:publisher>{safe_pub}</dc:publisher>'
    if pubdate:
        opf += f'\n    <dc:date>{pubdate}</dc:date>'
    if safe_isbn:
        opf += f'\n    <dc:identifier opf:scheme="ISBN">{safe_isbn}</dc:identifier>'
    opf += '\n  </metadata>\n  <guide/>\n</package>'
    return opf

# Write and apply
opf_content = make_opf(title, authors, bid, data["publisher"], data["pubdate"], data["isbn"])
with open("/tmp/meta.opf", "w") as f:
    f.write(opf_content)
subprocess.run(["calibredb", "set_metadata", "--with-library", "/books", str(bid), opf_path])
os.unlink(opf_path)
```

## Batch processing pattern (inside the container)

To process batches of books without metadata, run the script INSIDE the
container (not via docker exec for each book):

### Copy the script to the container
```bash
# Via Docker API tar archive
tar cvf - /caminho/script.py | curl -s --unix-socket /var/run/docker.sock \
  -X PUT "http://localhost/containers/calibre-web/archive?path=/tmp/" \
  -H "Content-Type: application/x-tar" --data-binary @-
```

### Run in background with a log
```bash
# Create exec that writes to a log file
exec_id=$(curl -s --unix-socket /var/run/docker.sock -X POST \
  http://localhost/containers/calibre-web/exec \
  -H "Content-Type: application/json" \
  -d '{"Cmd": ["sh", "-c", "python3 /tmp/script.py > /tmp/log 2>&1; echo DONE >> /tmp/log"],
       "AttachStdout": false, "AttachStderr": false}' | python3 -c "import sys,json;print(json.load(sys.stdin)['Id'])")

# Start detached
curl -s --unix-socket /var/run/docker.sock -X POST \
  "http://localhost/exec/$exec_id/start" \
  -H "Content-Type: application/json" -d '{"Detach": true}'
```

### Monitor progress
```bash
# Read log via archive API
curl -s --unix-socket /var/run/docker.sock -X GET \
  "http://localhost/containers/calibre-web/archive?path=/tmp/log" | tar xf - -O | tail -10

# Check whether the exec finished
curl -s --unix-socket /var/run/docker.sock -X GET \
  "http://localhost/exec/$exec_id/json" | python3 -c "import sys,json;d=json.load(sys.stdin);print(d.get('Running'), d.get('ExitCode'))"
```

### Use unbuffered output
Always use `sys.stdout.flush()` after each `print()` in the script, because
the `>` redirection in the shell buffers the output. Alternative:
`python3 -u /tmp/script.py` for unbuffered mode.

⚠️ **Even with flush, the Docker archive API can become unreachable while
the container is under network load.** The log only becomes reliably
visible after the script finishes. For real-time monitoring, write
the log to a mounted volume (e.g. `/books/__log.txt`) to read from the host.

### Example script (4 parallel workers)
```python
from concurrent.futures import ThreadPoolExecutor, as_completed

def process_book(book):
    # ... your logic here ...
    return (book["id"], book["title"], status)

with ThreadPoolExecutor(max_workers=4) as pool:
    futures = {pool.submit(process_book, b): b for b in books}
    for f in as_completed(futures):
        bid, title, status = f.result()
        print(f"[{n}/{total}] ID {bid}: {title[:35]} → {status}")
        sys.stdout.flush()
```

### Identify missing metadata
```bash
calibredb list --with-library /books --search "pubdate:false" --for-machine
```

## Via Calibre-Web UI (manual)

Calibre-Web has a "Download Metadata" button that searches Google Books + Amazon
simultaneously and fills in EVERYTHING (ISBN, publisher, cover, synopsis, tags). There is no
REST API for this — it is exclusive to the web interface.

**Manual flow:** Open the book in the UI → click "Download Metadata" →
select sources → apply.

## Combined Strategy (Real Coverage)

For maximum batch coverage, considering the limitations of each source:

1. **Open Library API (HTTP)** — fast batch (~1s/book), covers ~30% *English*
2. **Google Books API (HTTP)** — fast batch (~1s/book), covers ~15% *pt-BR*
3. **fetch-ebook-metadata -p Google** — slow fallback (~20s/book), marginal coverage
4. **Calibre-Web UI** — for the remaining ~70-85%, via the web interface

**Total automated coverage (OL + GB HTTP): ~15-30%** for pt-BR libraries.

**⚠️ Books that APIs never find:**
- Corrupted titles (Unknown, Documento2, file names)
- Obscure technical books (apostilas, cheat sheets, certification exams)
- Self-published or home-made editions
- Works with very generic title/author ("Histórias", "Nota do autor", "Berenice")
- Portuguese books with no entry in Open Library or Google Books

