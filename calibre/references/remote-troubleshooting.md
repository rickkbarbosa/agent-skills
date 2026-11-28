# Remote Calibre Web Troubleshooting (SSH)

> Diagnosing Calibre Web running on a remote server when the UI
> shows login but **0 books** (or silent errors).

---

## Quick checklist

```
1. Is the container running?      docker ps | grep calibre
2. UI responde?                    curl -s -o /dev/null -w '%{http_code}' http://localhost:8083
3. Where does Calibre Web point?  sqlite3 /config/app.db "SELECT config_calibre_dir FROM settings;"
4. Does metadata.db have books?    sqlite3 /books/metadata.db "SELECT COUNT(*) FROM books;"
5. DB permissions?                ls -la /books/metadata.db
6. Calibre Web logs?              tail -20 /config/calibre-web.log | grep -i error
```

---

## Symptom: UI shows login, but after authenticating — 0 books

### Step 1 — Library path in Calibre Web

```bash
docker exec calibre-web sqlite3 /config/app.db \
  "SELECT config_calibre_dir FROM settings;"
```

If it is empty or pointing to the wrong directory:

```bash
docker exec calibre-web sqlite3 /config/app.db \
  "UPDATE settings SET config_calibre_dir = '/books';"
docker restart calibre-web
```

### Step 2 — Empty database

If the `metadata.db` has 0 books, the `.opf` files are probably
intact on disk. Rebuild the database:

```bash
docker exec calibre-web calibredb restore_database \
  --really-do-it --with-library=/books/
```

**Possible errors during restore:**

| Error | Cause | Action |
|:-----|:------|:-----|
| `Empty file: .../metadata.opf` | Corrupted OPF (0 bytes) | Ignore — the book will not be restored. Find + delete the empty ones first: `find /books -name metadata.opf -empty` |
| `UNIQUE constraint failed: books.id` | Duplicate ID in the restore | Ignore — the rest proceeds |
| `Cannot restore preferences. Backup file not found.` | Normal — not an error | Ignore |

The restore produces a report at `calibre_db_restore_report.txt`.

### Step 3 — Permissions after restore

**⚠️ `restore_database` creates `metadata.db` as root:root (644).**
Calibre Web runs as user `abc` (UID 1000) and needs to write
to the database. Fix it immediately after the restore:

```bash
docker exec calibre-web chown abc:abc /books/metadata.db
docker restart calibre-web
```

**Symptom of wrong permissions:** Docker exec can read (`SELECT COUNT(*)`)
but the UI shows 0 books. Logs show:

```
apsw.ReadOnlyError: attempt to write a readonly database
```

---

## Symptom: `apsw.ReadOnlyError` even with correct permissions

**IT IS TRANSIENT.** Calibre Web may emit `ReadOnlyError` in the
first 2-3 minutes after `restore_database`. The error disappears on its own
when the internal processes (Metadata embedder, cover checker)
finish initializing the database in the new format.

**Only act if it persists for +5 minutes.** Then yes: `chown abc:abc`,
then `docker restart calibre-web`.

---

## SSH to a remote server

When the Hermes terminal has an SSH config with broken
key paths:

```bash
# Full bypass of config + agent + default keys
ssh -F /dev/null \
    -i ~/.ssh/id_rsa \
    -o IdentitiesOnly=yes \
    <user>@<IP> "docker ps | grep calibre"
```

| Flag | Function |
|:-----|:--------|
| `-F /dev/null` | Ignores `~/.ssh/config` (avoids an invalid IdentityFile) |
| `-i /path/to/key` | Uses ONLY this key |
| `-o IdentitiesOnly=yes` | Does not try the agent or default keys |

> ⚠️ **Key in the vault.** When the SSH key lives in Vaultwarden, restore it
> via vault-resolver and use `-F /dev/null -i /tmp/ssh-vault-key`:
> ```bash
> echo '{"ids":["ssh-id-rsa"]}' | vault-resolver resolve \
>   | python3 -c "import sys,json; print(json.load(sys.stdin)['values'].get('ssh-id-rsa',''))" \
>   > /tmp/ssh-vault-key && chmod 600 /tmp/ssh-vault-key
> # ... ssh -F /dev/null -i /tmp/ssh-vault-key ...
> rm -f /tmp/ssh-vault-key   # always clean up after use
> ```

### ⚠️ Large `docker exec` output breaks over SSH — use base64

**Symptom:** `calibredb list --fields ... --for-machine` for dozens of
books returns truncated, corrupted JSON, or turns into a compacted
reference (`<ccr:...>`) that does not expand in context — Hermes
compresses large outputs, and the SSH pipe makes the problem worse. The result
**is not readable** as JSON.

**Proven solution — base64 on the remote side:**

```bash
# 1. COLLECT: remote-side encoder preserves the entire JSON
ssh -F /dev/null -i /tmp/ssh-vault-key <user>@<IP> \
  "docker exec calibre-web sh -c 'calibredb list --library-path /books \
     --search \"author:Stephen King\" --fields id,title,authors,pubdate,publisher \
     --for-machine 2>/dev/null' | base64 -w0" > /tmp/b64.txt

# 2. DECODE locally
python3 -c "
import base64, json
raw = open('/tmp/b64.txt').read().strip()
data = base64.b64decode(raw).decode('utf-8')
start = data.find('[')                 # e.g. discards prompt prefixes
books = json.loads(data[start:])
print('Total:', len(books))"
```

Key points:
- **`base64 -w0`** at the end of the remote pipe avoids line breaks/breaks
  in the transmission.
- **Do not use redirect `docker exec ... > /tmp/f.json`** intending
  to read from the host: that writes **inside the container**, not on the host.
  For files on the remote host use `docker exec ... | base64`.
- If you need to save the CSV/list **to a file in the container itself**
  (e.g. `/tmp/x.json`), read it back with `docker exec calibre-web cat
  /tmp/x.json | base64` — never assume the file is on the host.
- For complete metadata (year=pubdate, publisher), use
  `--fields id,title,authors,pubdate,publisher` (there is NO publisher
  column in `books`; the field is `publisher`). `pubdate` with value
  `0101-01-01` = unknown date/year in Calibre.

### Common problem: "Connection closed" immediately

The server closes the connection before any authentication
attempt. Likely causes:

1. **IP blocked by fail2ban** — after multiple attempts
   with the wrong key, the server bans the IP. Wait a few minutes
   or try from another IP.
2. **Port other than 22** — check whether SSH runs on
   an alternative port (e.g. 86, 58, 2222).
3. **User does not exist** — confirm the remote user name.

### Ported environment

If the remote environment is a copy of the local one (same `metadata.db`,
same books), `restore_database` will produce the same result.
There is no need to re-apply author/title/tag fixes —
they are in the local database and were copied along.

---

## Reference: local/remote parity check

When the user says books "disappeared" and the remote should be
identical to the local:

```bash
# 1. Total count
docker exec calibre-web sqlite3 /books/metadata.db \
  "SELECT COUNT(*) FROM books;"

# 2. Count by author (e.g. Stephen King)
docker exec calibre-web sqlite3 /books/metadata.db \
  "SELECT a.name, COUNT(*) FROM books b \
   JOIN books_authors_link bal ON b.id = bal.book \
   JOIN authors a ON bal.author = a.id \
   WHERE a.name LIKE '%King%' \
   GROUP BY a.name;"

# 3. Compare with the local database or with the ghost removal report
# Ghosts (books without a format) are NOT lost — they were removed
# intentionally. Only books with a real file (.epub/.mobi/.pdf) survive.
```
