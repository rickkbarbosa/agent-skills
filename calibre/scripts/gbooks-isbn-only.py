#!/usr/bin/env python3
"""Google Books — find ISBN for books without an ISBN. Lightweight, 1 worker, 3s delay.
No cover download — metadata only (ISBN, publisher, pubdate).
Usage: docker exec calibre-web python3 /tmp/gbooks-isbn-only.py

Differences from gbooks-cover-fix.py:
  - ISBN/publisher only (no cover download)
  - 3s delay (more conservative)
  - Compact log
  - Exits on the first 403 quota error instead of continuing
"""
import json, sys, time, os, re, urllib.request, urllib.error, urllib.parse, subprocess

DELAY = 3.0
LOG_FILE = "/tmp/gbooks-isbn.log"

def log(msg):
    ts = time.strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a") as f:
        f.write(line + "\n")

def get_api_key():
    """Try vault-resolver, fall back to env var, fall back to /config/.env."""
    for method in [
        lambda: subprocess.run(
            ["vault-resolver", "resolve"],
            input=json.dumps({"ids": ["google-books/apiKey"]}).encode(),
            capture_output=True, timeout=20
        ),
        lambda: None  # env var
    ]:
        try:
            proc = method()
            if proc and proc.returncode == 0:
                result = json.loads(proc.stdout.decode())
                key = result.get("values", {}).get("google-books/apiKey", "")
                if key: return key
        except: pass
    key = os.environ.get("GOOGLE_API_KEY", "")
    if key: return key
    try:
        with open("/config/.env") as f:
            for line in f:
                if "GOOGLE_API_KEY" in line:
                    return line.strip().split("=", 1)[1].strip("\"'")
    except: pass
    return ""

def get_books_without_isbn():
    """Return the list of (id, title, author) without an ISBN."""
    r = subprocess.run(
        ["sqlite3", "/books/metadata.db"],
        input="SELECT b.id, b.title, a.name FROM books b "
              "JOIN books_authors_link bal ON b.id = bal.book "
              "JOIN authors a ON bal.author = a.id "
              "WHERE b.id NOT IN (SELECT book FROM identifiers WHERE type='isbn') "
              "ORDER BY b.id;",
        capture_output=True, text=True, timeout=30
    )
    books = []
    for line in r.stdout.strip().split("\n"):
        if not line or "|" not in line: continue
        parts = line.split("|", 2)
        books.append((int(parts[0]), parts[1], parts[2] if len(parts) > 2 else ""))
    return books

API_KEY = get_api_key()
if not API_KEY:
    log("❌ API Key not found")
    sys.exit(1)

BASE_URL = f"https://www.googleapis.com/books/v1/volumes?key={API_KEY}"

books = get_books_without_isbn()
log(f"📚 {len(books)} books without ISBN")

found = 0
quota_exhausted = False

for bid, title, author in books:
    if quota_exhausted:
        log(f"  ⏸️ Quota exhausted, stopping.")
        break

    q_title = re.sub(r'[^a-zA-Z0-9áéíóúâêîôûãõçÀÉÍÓÚÂÊÎÔÛÃÕÇ\s]', '', title).strip()[:80]
    q_author = re.sub(r'[^a-zA-Z0-9áéíóúâêîôûãõçÀÉÍÓÚÂÊÎÔÛÃÕÇ\s&,]', '', author).strip()[:40]
    query = f"intitle:{q_title}+inauthor:{q_author}"
    url = f"{BASE_URL}&q={urllib.parse.quote(query)}&maxResults=3"

    req = urllib.request.Request(url, headers={"User-Agent": "curl/8.12.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        if e.code == 403:
            log(f"  ⛔ 403 — quota exhausted!")
            quota_exhausted = True
            continue
        elif e.code == 429:
            log(f"  ⏳ 429 rate limit — waiting 15s...")
            time.sleep(15)
            continue
        else:
            log(f"  HTTP {e.code} — {e.reason}")
            time.sleep(DELAY)
            continue
    except Exception as e:
        log(f"  Error: {e}")
        time.sleep(DELAY)
        continue

    time.sleep(DELAY)

    if "items" not in data or not data["items"]:
        log(f"  ❌ ID {bid}: no results — {title[:50]}")
        continue

    vi = data["items"][0].get("volumeInfo", {})

    isbn = None
    for idf in vi.get("industryIdentifiers", []):
        if idf.get("type") in ("ISBN_13", "ISBN_10"):
            isbn = idf.get("identifier", "")
            break

    publisher = vi.get("publisher", "")
    pubdate = vi.get("publishedDate", "")

    if isbn or publisher:
        if isbn:
            sql = f"INSERT OR REPLACE INTO identifiers (book, type, val) VALUES ({bid}, 'isbn', '{isbn}');"
            r = subprocess.run(
                ["sqlite3", "/books/metadata.db", sql],
                capture_output=True, text=True, timeout=10
            )
            if r.returncode == 0:
                found += 1
                log(f"  ✅ ID {bid}: ISBN {isbn} — {title[:40]}")
            else:
                log(f"  ⚠️ ID {bid}: ISBN {isbn} but SQLite failed: {r.stderr[:80]}")
        else:
            log(f"  ℹ️  ID {bid}: no ISBN, publisher={publisher[:30]} — {title[:40]}")
    else:
        log(f"  ❌ ID {bid}: no metadata — {title[:40]}")

log(f"\n{'='*40}")
log(f"📊 Total: {len(books)} processed, {found} ISBNs found")
if quota_exhausted:
    log(f"⛔ Quota exhausted — stopped before completing all of them")
