---
name: hermes-redaction-and-remote-enrichment
title: "Hermes Redaction & Remote Enrichment"
description: "How to work around Hermes automatic API key redaction to do remote enrichment via Google Books API + SSH"
---

# Hermes Redaction Workaround — Remote Enrichment Without Exposing the Key

> How to run Google Books API enrichment from the Hermes HOST against a REMOTE
> Calibre Web (SSH), when the API key only exists in the vault and any output is redacted.

## The Problem

Hermes automatically redacts any string that looks like an API key
(pattern `AIza...`, `sk-...`, etc.) in **every tool output**:
terminal, read_file, logs. This includes the vault-resolver output:

```python
# What you see:
r = subprocess.run(["vault-resolver", "get", "google-books"], capture_output=True, text=True)
print(r.stdout)  # → "AIzaSy...SRMs"  (redacted, only 13 chars visible)

# What Python HAS in memory:
len(r.stdout.strip())  # → 39  (the REAL key is in the string, only the display is redacted)
```

Redaction is **visual** — it affects what you SEE in the outputs, but the
complete value is in the Python variable. You can use the key in HTTP
requests, you just cannot print or log it.

## Pattern: Local Script + Remote SSH

Instead of copying the script into the container (where vault-resolver does
not exist), run the script on the **Hermes host** and apply the results via SSH.

### Structure

```
Hermes host (RPi4)                     Remote server (<host>)
│                                        │
├─ vault-resolver get google-books       │
│   → API_KEY in memory (39 chars)       │
├─ Google Books API ── HTTP ───────────► googleapis.com
│   ← ISBN, cover_url                    │
├─ ssh <user>@server ───────────────────►  │
│   "docker exec calibre-web             │
│    sqlite3 ... INSERT INTO identifiers" │
│   "docker exec calibre-web             │
│    cp cover.jpg ..."                    │
└─ SCP cover.jpg ───────────────────►   /tmp/ → container
```

### Base script (gbooks_remote.py pattern)

```python
import subprocess, re, urllib.request, json

# 1. API Key — NEVER print, use in memory only
r = subprocess.run(
    ["vault-resolver", "get", "google-books"],
    capture_output=True, text=True, timeout=15
)
API_KEY = r.stdout.strip()  # len=39, real value in memory

# 2. Search the Google Books API
url = "https://www.googleapis.com/books/v1/volumes?q=%s&key=%s" % (query, API_KEY)
req = urllib.request.Request(url)
with urllib.request.urlopen(req, timeout=15) as resp:
    data = json.loads(resp.read().decode())

# 3. Apply on the remote server via SSH
def docker(cmd):
    ssh("docker exec calibre-web " + cmd)

docker("sqlite3 /books/metadata.db \"INSERT INTO identifiers(book,type,val) VALUES(%s,'isbn','%s')\"" % (lid, isbn))

# 4. Covers — download locally, scp, copy into the container
urllib.request.urlretrieve(cover_url, "/tmp/cover_%s.jpg" % livro_id)
subprocess.run(["scp", "-i", SSH_KEY, local_path, "<user>@server:/tmp/"])
docker("cp /tmp/cover_%s.jpg calibre-web:/tmp/")
docker("cp /tmp/cover_%s.jpg /books/%s/cover.jpg" % (livro_id, book_path))
```

### Advantages

- ✅ The key never leaves the Hermes host (no need to copy it to the remote container)
- ✅ Hermes redaction is bypassed — Python keeps the real value
- ✅ Single script, no dependencies in the container (only SQLite + calibredb)
- ✅ Real result: 439 books queried, ISBNs and covers applied

### ⚠️ Cautions

- **NEVER call `print(API_KEY)`** or log the key — Hermes redacts even
  in file logs. If you need to debug, print only the `len()`.
- **503 from Google Books is temporary** — retry with 2-3s backoff solves it.
  The script simply waits and tries the next one.
- **Timing**: ~2s per book (1 API call + 1-2 SSH commands). 439 books
  ≈ 15 minutes. Use `background=True, notify_on_complete=True`.
- **SSH key**: use `ssh-keys.sh restore id-rsa` to restore the key from the
  vault to a temporary file.
- **SSH key cleanup**: `rm -f /tmp/ssh-vault-*` after finishing.
