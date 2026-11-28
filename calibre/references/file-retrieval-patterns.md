# File Retrieval from Calibre — Verified Patterns

> Real cases of failure/success when retrieving book files
> from Calibre-Web. Use it as a diagnostic when HTTP downloads fail.

## Calibre-Web Download URLs (known failure)

**Documented URLs that did NOT work** with a valid session

| URL | HTTP | Note |
|-----|:----:|------------|
| `/download/3/epub/3.epub` | 404 | HTML shows the link, but it returns 404 |
| `/download/3/mobi/3.mobi` | 404 | Same |
| `/opds/download/3/epub/` | 404/401 | 401 without auth, 404 with auth |
| `/opds/download/3/mobi/` | 404/401 | Same |
| `/read/3/epub` | 200 | Reader HTML, not the file |
| `/admin/book/3` | 200 | Admin form |

**Probable cause:** Calibre-Web version or file permission
(files are `rwx------` for user `abc`, not `root`).

## Reliable Fallback: `docker cp`

```bash
# Direct socket (the proxy may be down)
DOCKER="docker -H unix:///var/run/docker.sock"

# 1. Find the file — search by name or extension
$DOCKER exec calibre-web sh -c \
  "find /books -type f \( -name '*.epub' -o -name '*.mobi' -o -name '*.pdf' \) -path '*belas*' 2>/dev/null"

# 2. Copy the file
$DOCKER cp calibre-web:/books/BelasAdormecidas.mobi /tmp/

# 3. Send to the user via MEDIA:
# → MEDIA:/tmp/BelasAdormecidas.mobi
```

## File Structure in the Container

```
/books/
├── metadata.db              ← Banco SQLite do Calibre
├── BelasAdormecidas.mobi    ← LOOSE FILE AT THE LIBRARY ROOT (1.5MB)
├── .calnotes/
├── .caltrash/
├── .DS_Store
├── Stephen King/
│   └── Belas adormecidas (3)/
│       └── cover.jpg        ← EMPTY FOLDER (cover only, no ebook)
│   └── O Iluminado (715)/   ← EMPTY FOLDER (not even a cover)
├── Isaac Asimov/
│   └── ...
└── ...
```

**Observed pattern:** some books have the file (.epub/.mobi/.pdf)
loose in the `/books/` root, while the per-author/title folder only has the cover.
Others are inside the folder. Do not trust the structure — use `find`.

## Fresh Login (CSRF) — for HTTP debugging

If you want to try the HTTP download again:

```bash
# 1. Get the CSRF token
CSRF=$(curl -c /tmp/cw_cookies.txt -s "http://<gateway-ip>:8083/login" \
  2>&1 | grep -oP 'name="csrf_token".*?value="\K[^"]+')

# 2. Login
curl -b /tmp/cw_cookies.txt -c /tmp/cw_cookies.txt \
  "http://<gateway-ip>:8083/login" \
  -d "csrf_token=$CSRF&username=admin&password=<password>&submit="

# 3. Try the download
curl -b /tmp/cw_cookies.txt -L \
  "http://<gateway-ip>:8083/download/3/epub/3.epub" \
  -o /tmp/book.epub -w "%{http_code}"

# 4. If 404 again, use docker cp — HTTP is unpredictable
```

## Book Identification

OPDS search may return an `id` different from the real Calibre DB.
In the real case: OPDS showed `7520` as the book ID, but the
download URL used `3` (Calibre DB ID). The reliable path:

1. OPDS search → get the ID (e.g. `7520`)
2. Fetch details via `/book/{id}` in the UI (e.g. `/book/3`)
3. Confirm the real ID by looking at the download links on the page
4. Use the real ID in `docker exec calibredb` and in `docker cp`
