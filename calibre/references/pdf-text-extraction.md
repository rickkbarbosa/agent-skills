# Extracting Text from Calibre PDF Books

> How to extract text from Calibre library PDFs for processing with AI.

## Method 1: pdfminer.six (recommended)

```bash
# Copy the PDF to a working location
# (via Docker socket, if in a separate container)
curl -s --unix-socket /run/docker.sock \
  "http://localhost/containers/calibre-web/archive\
?path=$(python3 -c "import urllib.parse; \
  print(urllib.parse.quote('/books/Author/Title (id)/book.pdf'))")" \
  -o /tmp/book.tar
tar xf /tmp/book.tar -C /tmp

# Install and extract
uv pip install pdfminer.six
python3 -c "
from pdfminer.high_level import extract_text
text = extract_text('/tmp/book.pdf', maxpages=30)
print(text)
"
```

### Useful `extract_text` parameters

| Parameter | Use | Default |
|-----------|-----|--------|
| `maxpages=N` | Extract only the first N pages | `None` (all) |
| `page_numbers=set(range(40,85))` | Specific page range | `None` (all) |
| `password='...'` | Protected PDF | `None` |

## Method 2: ebook-convert (Calibre CLI)

```bash
# Inside the calibre-web container:
docker exec calibre-web ebook-convert \
  "/books/Author/Book (id)/book.pdf" \
  /tmp/book.txt
```

⚠️ **Limitation:** `ebook-convert` can be **very slow** on large PDFs
(>100 pages) — 90s+ timeouts are common. Use pdfminer for fast extractions.

## Method 3: Via MCP `get_book_details`

Returns only **metadata** (id, title, authors, publisher, language,
formats, has_cover, tags) — **not** the book content.

```python
get_book_details(book_id=357)
```

## Tips

- PDFs with **compressed streams** (FlateDecode, JBIG2Decode) require
  pdfminer or an equivalent — manual binary parsing does not work.
- `ebook-convert --output-profile=generic` does NOT exist; use it without `--output-profile`.
- For books with clean metadata, `calibredb show_metadata` already gives
  title, author, tags, language.
- The MCP `get_book_details` may return title="Calibre-Web" instead
  of the real title — this is a known HTML scraping bug. Use
  `calibredb show_metadata` as a fallback.
