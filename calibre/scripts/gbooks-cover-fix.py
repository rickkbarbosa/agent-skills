#!/usr/bin/env python3
"""
Google Books API — fetch covers + ISBN for Calibre books missing cover/ISBN.

Usage: python3 gbooks-cover-fix.py  (runs outside the container, uses docker exec)

Resolves the vault key at runtime. NEVER hardcode the key.

Critical fixes accumulated over time:
  - User-Agent MUST be curl/8.12.0 (Mozilla/5.0 gets 503)
  - URL: ?key=X&q=... (NEVER ?key=X?q=... — a double ? breaks it)
  - ISBN via SQLite (calibredb does NOT support --field isbn:)
  - Cover with stop/start fallback on write-lock
  - 1 worker + 2.5s delay + 7/12/17s backoff for 503
"""

import json, sys, time, os, re, urllib.request, urllib.error, urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
import subprocess

def get_api_key():
    proc = subprocess.run(
        ["vault-resolver", "resolve"],
        input=json.dumps({"ids": ["google-books/apiKey"]}).encode(),
        capture_output=True, timeout=20
    )
    result = json.loads(proc.stdout.decode())
    return result.get("values", {}).get("google-books/apiKey", "") or os.environ.get("GOOGLE_API_KEY", "")

API_KEY = get_api_key()
if not API_KEY:
    print("❌ API Key not found in the vault nor in GOOGLE_API_KEY")
    sys.exit(1)

BASE_URL = f"https://www.googleapis.com/books/v1/volumes?key={API_KEY}"
DELAY = 2.5            # 2.5s between calls (1 worker)
MAX_WORKERS = 1         # 1 worker to avoid serial 503s
LIBRARY = "/books"
LOG_FILE = "/tmp/gbooks-progress.log"
UA = "curl/8.12.0"

def log(msg):
    ts = time.strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    try:
        with open(LOG_FILE, "a") as f:
            f.write(line + "\n")
    except:
        pass

def search_google_books(title, author, isbn=None):
    """Search a book on Google Books. Tries ISBN first, then title+author."""
    if isbn:
        query = f"isbn:{isbn}"
    else:
        q_title = re.sub(r'[^a-zA-Z0-9áéíóúâêîôûãõçÀÉÍÓÚÂÊÎÔÛÃÕÇ\s]', '', title)
        q_title = q_title.strip()[:80]
        q_author = re.sub(r'[^a-zA-Z0-9áéíóúâêîôûãõçÀÉÍÓÚÂÊÎÔÛÃÕÇ\s&,]', '', author or '')
        q_author = q_author.strip()[:40]
        query = f'intitle:{q_title}+inauthor:{q_author}'

    url = f"{BASE_URL}&q={urllib.parse.quote(query)}&maxResults=3"
    req = urllib.request.Request(url, headers={"User-Agent": UA})

    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read())
                if "items" in data and len(data["items"]) > 0:
                    return data["items"][0]
                return None
        except urllib.error.HTTPError as e:
            if e.code == 503 and attempt < 2:
                wait = 7 + attempt * 5  # 7s, then 12s
                log(f"  503 retry {attempt+1}/3 (waiting {wait}s)...")
                time.sleep(wait)
                continue
            elif e.code == 403:
                log(f"  403 — quota exhausted?")
                return {"_quota_exhausted": True}
            else:
                log(f"  HTTP {e.code}")
                return None
        except Exception as e:
            log(f"  Error: {e}")
            return None
    return None

def get_cover_url(volume_info):
    if "imageLinks" in volume_info:
        for size in ["extraLarge", "large", "medium", "small", "thumbnail"]:
            if size in volume_info["imageLinks"]:
                url = volume_info["imageLinks"][size].replace("&zoom=1", "&zoom=2")
                return url
    return None

def download_cover(url, dest_path):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    data = urllib.request.urlopen(req, timeout=20).read()
    if len(data) < 1000:
        return False, f"image too small ({len(data)} bytes)"
    if data[:2] in (b'\xff\xd8',) or data[:4] in (b'\x89PNG', b'GIF8'):
        with open(dest_path, "wb") as f:
            f.write(data)
        return True, f"OK ({len(data)} bytes)"
    return False, f"unrecognized format"

def calibredb_cmd(args):
    env = os.environ.copy()
    env["DOCKER_HOST"] = "unix:///var/run/docker.sock"
    cmd = ["docker", "exec", "calibre-web", "calibredb"] + args
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60, env=env)
    return r.stdout, r.stderr, r.returncode

def apply_cover(book_id, cover_path_in_container):
    """Apply cover via calibredb, with stop/start fallback on write-lock."""
    env = os.environ.copy()
    env["DOCKER_HOST"] = "unix:///var/run/docker.sock"
    stdout, stderr, rc = calibredb_cmd([
        "set_metadata", "--with-library", LIBRARY,
        str(book_id), "--field", f"cover:{cover_path_in_container}"
    ])
    if rc == 0:
        return True, stderr
    if "Another calibre program" in stderr:
        log(f"  Write-lock detected, stop/start container...")
        subprocess.run(["docker", "stop", "calibre-web"], capture_output=True, timeout=30, env=env)
        time.sleep(2)
        subprocess.run(["docker", "start", "calibre-web"], capture_output=True, timeout=30, env=env)
        time.sleep(3)
        stdout2, stderr2, rc2 = calibredb_cmd([
            "set_metadata", "--with-library", LIBRARY,
            str(book_id), "--field", f"cover:{cover_path_in_container}"
        ])
        return rc2 == 0, stderr2
    return False, stderr

def apply_metadata(book_id, volume_info):
    """Apply metadata (ISBN via SQLite, publisher/pubdate via calibredb)."""
    vi = volume_info.get("volumeInfo", {})
    isbn = None
    for idf in vi.get("industryIdentifiers", []):
        if idf.get("type") in ("ISBN_13", "ISBN_10"):
            isbn = idf.get("identifier", "")
            break
    publisher = vi.get("publisher", "")
    pubdate = vi.get("publishedDate", "")

    if not isbn and not publisher:
        return False, "no new metadata"

    # ISBN via SQLite (calibredb does NOT support --field isbn:)
    if isbn:
        sql = f"INSERT OR REPLACE INTO identifiers (book, type, val) VALUES ({book_id}, 'isbn', '{isbn}');"
        env = os.environ.copy()
        env["DOCKER_HOST"] = "unix:///var/run/docker.sock"
        rc = subprocess.run(
            ["docker", "exec", "calibre-web", "sh", "-c",
             f"sqlite3 /books/metadata.db \"{sql}\""],
            capture_output=True, text=True, timeout=15, env=env
        )
        if rc.returncode == 0:
            log(f"  ISBN {isbn} saved via SQLite ✅")
        else:
            log(f"  ISBN SQLite failed: {rc.stderr[:100]}")
            # Fallback: stop the container
            log(f"  stop/start fallback...")
            subprocess.run(["docker", "stop", "calibre-web"], capture_output=True, timeout=30, env=env)
            time.sleep(2)
            subprocess.run(["docker", "start", "calibre-web"], capture_output=True, timeout=30, env=env)
            time.sleep(2)
            rc2 = subprocess.run(
                ["docker", "exec", "calibre-web", "sh", "-c",
                 f"sqlite3 /books/metadata.db \"{sql}\""],
                capture_output=True, text=True, timeout=15, env=env
            )
            if rc2.returncode == 0:
                log(f"  ISBN {isbn} saved via SQLite (fallback) ✅")
            else:
                log(f"  ISBN SQLite failed even after stop/start: {rc2.stderr[:100]}")

    if publisher:
        calibredb_cmd([
            "set_metadata", "--with-library", LIBRARY,
            str(book_id), "--field", f"publisher:{publisher}"
        ])
    if pubdate:
        calibredb_cmd([
            "set_metadata", "--with-library", LIBRARY,
            str(book_id), "--field", f"pubdate:{pubdate}"
        ])

    log(f"  Metadata: ISBN={isbn or 'N/A'} | Publisher={publisher or 'N/A'} | Date={pubdate or 'N/A'}")
    return True, f"ISBN={isbn} Publisher={publisher}"

def get_books_info():
    """List books without a cover and without an ISBN."""
    env = os.environ.copy()
    env["DOCKER_HOST"] = "unix:///var/run/docker.sock"
    r = subprocess.run(
        ["docker", "exec", "calibre-web", "calibredb", "list",
         "--with-library", LIBRARY, "--for-machine"],
        capture_output=True, text=True, timeout=30, env=env)
    books = json.loads(r.stdout)
    books_map = {b["id"]: b for b in books}

    r2 = subprocess.run(
        ["docker", "exec", "calibre-web", "calibredb", "search",
         "--with-library", LIBRARY, "cover:false"],
        capture_output=True, text=True, timeout=15, env=env)
    sem_capa_ids = set(int(x) for x in r2.stdout.strip().split(",") if x.strip())

    r3 = subprocess.run(
        ["docker", "exec", "calibre-web", "calibredb", "search",
         "--with-library", LIBRARY, "isbn:false"],
        capture_output=True, text=True, timeout=15, env=env)
    sem_isbn_ids = set(int(x) for x in r3.stdout.strip().split(",") if x.strip())

    needs_cover = [books_map[i] for i in sem_capa_ids if i in books_map]
    needs_isbn = [books_map[i] for i in sem_isbn_ids if i in books_map]
    return needs_cover, needs_isbn, books_map

def process_book(book):
    """Process a book: search Google Books, try cover + metadata."""
    bid = book["id"]
    title = book.get("title", "Unknown")
    author = book.get("authors", "Unknown")
    isbn = book.get("isbn", "")

    log(f"[{bid}] {title[:50]} — {author[:30]}")
    result = search_google_books(title, author, isbn if isbn else None)

    if result is None:
        log(f"  Google Books: no results")
        return {"id": bid, "status": "no_results"}
    if result.get("_quota_exhausted"):
        log(f"  ⛔ QUOTA EXHAUSTED!")
        return {"id": bid, "status": "quota_exhausted"}

    vi = result.get("volumeInfo", {})
    cover_url = get_cover_url(vi)
    cover_applied = False
    if cover_url:
        cover_path = f"/tmp/cover_{bid}.jpg"
        try:
            success, msg = download_cover(cover_url, cover_path)
            if success:
                env = os.environ.copy()
                env["DOCKER_HOST"] = "unix:///var/run/docker.sock"
                subprocess.run(["docker", "cp", cover_path, f"calibre-web:{cover_path}"],
                              capture_output=True, timeout=30, env=env)
                ok, err = apply_cover(bid, cover_path)
                if ok:
                    cover_applied = True
                    log(f"  ✅ Cover applied! ({msg})")
                else:
                    log(f"  ❌ Failed to apply cover: {err[:100]}")
            else:
                log(f"  ⚠️ Cover download: {msg}")
        except Exception as e:
            log(f"  ❌ Cover error: {e}")
        finally:
            if os.path.exists(cover_path):
                os.remove(cover_path)
    else:
        log(f"  No cover on Google Books")

    meta_applied = False
    meta_applied, meta_msg = apply_metadata(bid, result)
    if meta_applied:
        log(f"  ✅ {meta_msg}")

    return {"id": bid, "title": title, "author": author, "status": "ok",
            "cover": cover_applied, "meta": meta_applied,
            "volume_title": vi.get("title", "")}

def main():
    log("=== Google Books Cover+Metadata Fix ===")
    needs_cover, needs_isbn, _ = get_books_info()
    log(f"\nBooks without cover: {len(needs_cover)}")
    log(f"Books without ISBN: {len(needs_isbn)}")

    if not needs_cover and not needs_isbn:
        log("Nothing to do! ✅")
        return

    all_to_process = needs_cover + needs_isbn
    log(f"\nTotal to process: {len(all_to_process)}")

    results = {"cover_ok": 0, "meta_ok": 0, "errors": 0, "quota_hit": False}

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        future_map = {}
        for i, book in enumerate(all_to_process):
            f = executor.submit(process_book, book)
            future_map[f] = book
            time.sleep(DELAY)

        for f in as_completed(future_map):
            try:
                r = f.result()
                if r["status"] == "quota_exhausted":
                    results["quota_hit"] = True
                    break
                if r.get("cover"): results["cover_ok"] += 1
                if r.get("meta"): results["meta_ok"] += 1
            except Exception as e:
                log(f"Worker error: {e}")
                results["errors"] += 1

    log(f"\n=== SUMMARY ===")
    log(f"Covers applied: {results['cover_ok']}")
    log(f"Metadata enriched: {results['meta_ok']}")
    log(f"Errors: {results['errors']}")
    log(f"Quota exhausted: {results['quota_hit']}")

    result_file = "scripts/gbooks-result.json"
    with open(result_file, "w") as f:
        json.dump(results, f, indent=2)
    log(f"Result saved to {result_file}")

if __name__ == "__main__":
    main()
