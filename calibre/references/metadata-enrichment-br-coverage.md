# Metadata and Cover Coverage — Brazilian Editions

> Notes from the 2026-07-12 cleanup session.
> Most Brazilian (978-85) and Portuguese (978-989) ISBNs **have no cover**
> in Open Library — the API returns HTTP 200 with a 1×1px placeholder GIF (43 bytes).

## Coverage by Source

### Open Library Covers API
- **International ISBNs:** ~80% have a cover. Responds with HTTP 302 (redirect) to the real image.
- **Brazilian ISBNs (978-85):** ~15% have a cover. Responds with HTTP 200 + placeholder GIF.
- **Portuguese ISBNs (978-989):** ~5% have a cover.
- **Placeholder:** GIF89a, 1×1px, 43 bytes, always HTTP 200.
  ```python
  # Placeholder detectable by:
  data[:6] == b'GIF89a' and len(data) == 43
  ```

### Open Library Search API
- **Endpoint:** `https://openlibrary.org/search.json?q=intitle:"{title}"+inauthor:"{author}"&limit=3`
- **pt-BR coverage:** ~0% for Brazilian editions. Titles exist in the textual catalog, but with no ISBN or cover associated.
- **International coverage:** ~30% find publisher/pubdate.

### Google Books API (with vault key)

**Most effective source for Brazilian editions.** Key saved in Vaultwarden
as `google-books/apiKey`. Retrieve it with `vault-resolver resolve` and use
it as the `GOOGLE_BOOKS_KEY` env var or in the `&key=` parameter of the URL.

- **Endpoint:** `https://www.googleapis.com/books/v1/volumes?q=...&key={KEY}`
- **pt-BR coverage:** ~50% (142 covers + 93 ISBN+cover out of 734 attempts)
- **Rate limit:** ~1000 queries/day on the free quota (starts returning 503 near the end)
- **Script:** `scripts/bulk-google-books.py`

```python
import subprocess, json
proc = subprocess.run(
    ["vault-resolver", "resolve"],
    input=json.dumps({"ids": ["google-books"]}).encode(),
    capture_output=True, timeout=20)
key = json.loads(proc.stdout.decode())["values"]["google-books"]

url = f"https://www.googleapis.com/books/v1/volumes?q=intitle:{q}+inauthor:{a}&key={key}&maxResults=3"
```

### fetch-ebook-metadata
- **Open Library plugin:** fast but 0% pt-BR.
- **Google plugin:** 30s timeout, ~10% pt-BR coverage.
- **Amazon plugin:** does not work headless (Qt WebEngine crashes).
- **Conclusion:** unfeasible for batches >20 books.

## Real Results (2026-07-12)

### Open Library Covers (ISBN only, 361 books)

| Result | Qty | % |
|:----------|:---:|:-:|
| Cover applied (COVER_OK) | 54 | 15% |
| No cover in OL (NO_COVER) | 284 | 79% |
| Application failure | 23 | 6% |

### Google Books API with key (734 books — 284 covers + 450 ISBN+cover)

| Result | Qty | % |
|:----------|:---:|:-:|
| Covers applied (books with ISBN) | 142 | 50% |
| ISBN + metadata + cover (no ISBN) | 93 | 21% |
| No data | 497 | 69% |
| **Total improved** | **235** | **32%** |

## Recommendations for Resuming

1. ✅ **Google Books API Key (already configured)** — key `google-books/apiKey`
   in the vault, 235 books improved. Run again with `bulk-google-books.py`
   for the 357 still missing.
2. **Calibre Web UI** — the "Download Metadata" button uses Google Books with
   a session cookie, working for ~60% of Brazilian books.
3. **Fnac.pt / Bertrand / Wook** — all blocked by DataDome/Cloudflare.
   Unfeasible for automated scraping.
