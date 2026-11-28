# OPDS Raw Access — Search and Details via curl

> Fallback for when the Calibre MCP tools did not load.
> Uses `curl` + OPDS XML directly against Calibre-Web.

## Pre-check — is the sidecar alive?

```bash
curl -s -m3 http://calibre-mcp:8085/ 2>&1
# → "Not Found" = sidecar OK, but tools did not load
# → DNS error = sidecar off the network
```

## ⚠️ Quirk: the hostname `calibre-web` may not resolve

From the Hermes container, `calibre-web` may fail with `Name or service not known`
even while on the same Docker network. **Solution:** find the gateway IP
with `ping -c1 calibre-mcp` — the gateway is usually the same prefix with `.1`:

```bash
# Discover the gateway
ping -c1 calibre-mcp                    # → <sidecar-ip>
# Gateway: <gateway-ip>
```

**All IPs on the network answer on port 8083** (Docker NAT). Use the gateway (`.1`).

## Credentials

OPDS uses Basic Auth. Local default: `admin / <password>`.

```bash
AUTH="admin:<password>"
GW="<gateway-ip>"
```

## Searching books via OPDS

```bash
curl -s -u "$AUTH" "http://$GW:8083/opds/search?query=Stephen+King"
```

Returns Atom XML with one `<entry>` per book. Important fields:

- `<title>` — title
- `<author><name>` — author(s)
- `<publisher><name>` — publisher
- `<published>` — ISO publication date
- `<content>` — description/synopsis (HTML)
- `<id>` — UUID `urn:uuid:...`, the end = external ID
- `<link rel="http://opds-spec.org/acquisition" href="/opds/download/{DB_ID}/...">` — **this is where the real DB ID is**
- `<link rel="http://opds-spec.org/image" href="/opds/cover/{DB_ID}">` — cover URL

### ⚠️ Display ID vs Real ID

The `ID` column of `calibre-cli.py search` shows an **external identifier**
(extracted from the end of the UUID), **not** the real ID in the Calibre database.

The **real ID** is in the download link path:
```
/opds/download/3/mobi/   → ID = 3  (real)
```

**ID from search:**
```
urn:uuid:facfa9b7-be62-4ec1-8766-7764614a7520  → display = 7520 (not the DB ID)
```

To get the real ID, extract the number from the acquisition `href`:
```python
# In Python, from the OPDS XML:
import re
acq_link = entry.find('.//atom:link[@rel="http://opds-spec.org/acquisition"]', ns)
if acq_link is not None:
    href = acq_link.get("href", "")
    match = re.search(r'/opds/download/(\d+)/', href)
    if match:
        db_id = match.group(1)  # ← real Calibre ID
```

## See a book's full details

With the real DB ID in hand:

```bash
# Via OPDS (may fail for some IDs)
curl -s -u "$AUTH" "http://$GW:8083/opds/book/$DB_ID"

# Via direct search (always works)
curl -s -u "$AUTH" "http://$GW:8083/opds/search?query=$TITULO"
```

Searching by title gives more information than the `/opds/book/{id}` endpoint
in some Calibre-Web versions.

## Extract specific fields from the XML

```bash
# Title
curl -s -u "$AUTH" "http://$GW:8083/opds/search?query=Belas" | \
  grep -oP '<title>\K[^<]+'

# Publisher
curl -s -u "$AUTH" "http://$GW:8083/opds/search?query=Belas" | \
  grep -oP '<publisher><name>\K[^<]+'

# Publication date
curl -s -u "$AUTH" "http://$GW:8083/opds/search?query=Belas" | \
  grep -oP '<published>\K[^<]+'

# Real DB ID (from the epub download link)
curl -s -u "$AUTH" "http://$GW:8083/opds/search?query=Belas" | \
  grep -oP '/opds/download/\K\d+(?=/epub/)'

# Cover URLs
curl -s -u "$AUTH" "http://$GW:8083/opds/search?query=Belas" | \
  grep -oP '/opds/cover/\d+'
```

## Complete example — search flow

```python
from hermes_tools import terminal
import re

GW = "<gateway-ip>"
AUTH = "admin:<password>"
QUERY = "Stephen King"

# 1. Search
result = terminal(f'''curl -s -u "{AUTH}" "http://{GW}:8083/opds/search?query={QUERY.replace(' ', '+')}"''')
xml_body = result["output"]

# 2. Extract entries (manual parse or with python xml.etree)
# Ideally use execute_code for XML parsing.
# For a quick answer, grep the titles.
```

## Notes

- The OPDS XML may contain HTML in `<content>` — the `type="xhtml"` attribute means
  that HTML entities need to be decoded.
- Books with multiple authors appear as multiple `<author>` entries.
- The search OPDS is cached by Calibre-Web — results reflect the state
  of the database at the time of the last indexing.
- If Calibre-Web requires another port, the default value is 8083.
