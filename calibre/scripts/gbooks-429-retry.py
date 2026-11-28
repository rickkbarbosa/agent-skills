#!/usr/bin/env python3
"""
Retry Google Books for books that got HTTP 429 in the previous run.
Only queries the specific IDs, without wasting quota.
Usage: python3 scripts/gbooks-429-retry.py
"""
import json, sys, time, os, re, urllib.request, urllib.error, urllib.parse, subprocess

DELAY = 5.0
LIBRARY = "/books"
LOG_FILE = "/tmp/gbooks-429-retry.log"

API_KEY = ""
try:
    proc = subprocess.run(
        ["vault-resolver", "resolve"],
        input=json.dumps({"ids": ["google-books/apiKey"]}).encode(),
        capture_output=True, timeout=20
    )
    result = json.loads(proc.stdout.decode())
    API_KEY = result.get("values", {}).get("google-books/apiKey", "")
except: pass

if not API_KEY:
    print("API Key not found")
    sys.exit(1)

BASE_URL = f"https://www.googleapis.com/books/v1/volumes?key={API_KEY}"
RETRY_IDS = []  # Fill with IDs that got 429

def log(msg):
    ts = time.strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a") as f:
        f.write(line + "\n")

def get_books_to_process():
    env = os.environ.copy()
    env["DOCKER_HOST"] = "unix:///var/run/docker.sock"
    
    r = subprocess.run(["docker", "exec", "calibre-web", "calibredb", "search",
         "--library-path", LIBRARY, "isbn:false"],
        capture_output=True, text=True, timeout=15, env=env)
    sem_isbn = set(int(x) for x in r.stdout.strip().split(",") if x.strip())
    
    r2 = subprocess.run(["docker", "exec", "calibre-web", "calibredb", "search",
         "--library-path", LIBRARY, "cover:false"],
        capture_output=True, text=True, timeout=15, env=env)
    sem_capa = set(int(x) for x in r2.stdout.strip().split(",") if x.strip())
    
    r3 = subprocess.run(["docker", "exec", "calibre-web", "calibredb", "list",
         "--library-path", LIBRARY, "--for-machine"],
        capture_output=True, text=True, timeout=15, env=env)
    all_books = {b["id"]: b for b in json.loads(r3.stdout)}
    
    to_process = []
    for bid in RETRY_IDS:
        if bid in all_books and (bid in sem_isbn or bid in sem_capa):
            to_process.append(all_books[bid])
    return to_process, sem_isbn, sem_capa

def search_gb(title, author):
    q_title = re.sub(r'[^a-zA-Z0-9\s]', '', title)[:80]
    q_author = re.sub(r'[^a-zA-Z0-9\s&,]', '', author or '')[:40]
    query = f'intitle:{q_title}+inauthor:{q_author}'
    url = f"{BASE_URL}&q={urllib.parse.quote(query)}&maxResults=3"
    req = urllib.request.Request(url, headers={"User-Agent": "curl/8.12.0"})
    
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read())
                if "items" in data and len(data["items"]) > 0:
                    return data["items"][0]
                return None
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and attempt < 2:
                wait = 10 + attempt * 10
                log(f"  {e.code} retry {attempt+1}/3 ({wait}s)")
                time.sleep(wait)
                continue
            elif e.code == 403:
                log(f"  quota exhausted")
                return {"_quota_exhausted": True}
            else:
                return None
        except:
            return None
    return None

def save_isbn(book_id, isbn):
    env = os.environ.copy()
    env["DOCKER_HOST"] = "unix:///var/run/docker.sock"
    sql = f"INSERT OR REPLACE INTO identifiers (book, type, val) VALUES ({book_id}, 'isbn', '{isbn}');"
    r = subprocess.run(
        ["docker", "exec", "calibre-web", "sh", "-c",
         f"sqlite3 /books/metadata.db \"{sql}\""],
        capture_output=True, text=True, timeout=15, env=env)
    return r.returncode == 0

def main():
    log("=== Retry 429 ===")
    if not RETRY_IDS:
        log("No IDs configured. Edit RETRY_IDS.")
        return
    to_process, sem_isbn, sem_capa = get_books_to_process()
    log(f"To process: {len(to_process)}")
    if not to_process:
        log("Nothing to do!")
        return
    results = {"cover_ok": 0, "meta_ok": 0}
    for book in to_process:
        bid = book["id"]
        log(f"[{bid}] {book['title'][:40]}")
        time.sleep(DELAY)
        result = search_gb(book["title"], book.get("authors",""))
        if not result or result.get("_quota_exhausted"):
            if result and result.get("_quota_exhausted"):
                log("  quota exhausted")
                break
            continue
        vi = result.get("volumeInfo", {})
        isbn = None
        for idf in vi.get("industryIdentifiers", []):
            if idf.get("type") in ("ISBN_13", "ISBN_10"):
                isbn = idf.get("identifier", "")
                break
        if isbn and bid in sem_isbn and save_isbn(bid, isbn):
            log(f"  ISBN {isbn}")
            results["meta_ok"] += 1
    log(f"\nISBNs: {results['meta_ok']}")

if __name__ == "__main__":
    main()
