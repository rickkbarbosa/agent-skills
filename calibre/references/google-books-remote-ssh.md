# Google Books Remote Enrichment via SSH + Vault

## Real Workflow (440 books processed)

The enrichment was done from the **Hermes host** (not inside the container),
using SSH to the remote server, and vault-resolver for the API key.

### Architecture

```
Hermes Host
├── vault-resolver get google-books  →  API Key (in RAM, redacted in the output)
├── python3 /tmp/gbooks_remote.py   →  script local
│   ├── ssh <user>@<host>      →  SQLite query (books without an ISBN)
│   ├── GET books.googleapis.com    →  search by title + author
│   ├── ssh (INSERT identifiers)    →  applies the ISBN to the remote DB
│   └── scp (cover.jpg) + ssh (cp)  →  applies the cover in the container
└── notify_on_complete=true         →  Hermes notifies when it finishes
```

### API Key Resolution

vault-resolver returns the key masked in every output (`AIzaSy...SRMs`),
but the **real 39-char value is in the RAM variable** of the subprocess.
Hermes redacts it visually, but Python has the complete string:

```python
r = subprocess.run(
    ["vault-resolver", "get", "google-books"],
    capture_output=True, text=True, timeout=15
)
key = r.stdout.strip()  # len=39, REAL value despite being masked in the display
```

**Never use `print(key)`** — Hermes redacts it. Use the key only in
HTTP requests and discard it after use.

### Real Result

| Metric | Value |
|---------|-------|
| Total processed | 440 |
| ISBNs applied | 48 |
| Covers applied | 42 |
| No result from the API | 62 |
| Failures (503) | 310 |
| **Useful coverage** | **~11%** |

### Problem: 503 Service Unavailable

The Google Books API returned 503 on **70% of the calls**. The script had
retry with 2.5s backoff, but it was not enough. Possible causes:

- Peak hours (late afternoon)
- Free quota being shared across multiple requests
- That specific endpoint may be unstable

**Suggested improvement:** implement retry with exponential backoff
(7s/12s/20s) for 503, and try at a time of lower load.

### How to replicate

```bash
# 1. Copy script
scp -i /tmp/ssh-vault-XXXXXXX /tmp/gbooks_remote.py <user>@<IP>:/tmp/

# 2. Run (depends on the local vault-resolver, not the remote server)
python3 /tmp/gbooks_remote.py

# 3. Or in the background
terminal(background=True, notify_on_complete=True, command="python3 /tmp/gbooks_remote.py")
```

### Script dependencies

- Python 3 stdlib (no external packages)
- vault-resolver on the PATH (`vault-resolver`)
- SSH key in `/tmp/ssh-vault-*` (restored from the vault)
- Access to the remote server via SSH + Docker
