# Kavita + Calibre — Integration on the Same Server

> Kavita (self-hosted digital library) + Calibre-Web can coexist on the same server and even share the same books directory.

## Real Environment

- **Server:** <host> (hostname: <host>)
- **Calibre-Web:** port 8083 (container `calibre-web`)
- **Kavita:** port 5000 (container `kavita`)
- **Shared directory:** `<library-root>/` → `/books` in both containers

## Calibre + Kavita: Can They Share the Same Directory?

**Yes, with no conflicts.** Reasons:

| Aspect | Calibre-Web | Kavita |
|:--------|:-----------|:-------|
| **Writes to disk?** | ✅ Yes (imports, converts, edits metadata) | ❌ **Never** (only reads the files) |
| **Metadata** | `metadata.opf` + `metadata.db` (SQLite) | Its own database in `/kavita/config/` |
| **Organization** | `Author/Book (ID)/files` | Reads the EPUBs' **internal** metadata |
| **Potential conflict** | None — Kavita is read-only | None — it does not touch the structure |

### Caveats

1. **Kavita ignores parentheses in names** — the wiki says: *"anything between () will be removed from the series name"*. So `As Criancas do Milharal (1351)` becomes `As Criancas do Milharal` — actually beneficial (it strips the Calibre IDs).

2. **The `Author/Book (ID)/` structure is not ideal for Kavita** — it was designed for `Series/Volume/file`. With the Calibre structure, it interprets the author folder as the "series" and the title as the "volume". **It works**, but it is not perfect.

3. **Kavita prefers the EPUB internal metadata** — it reads `dc:title` and `dc:creator` from inside the file. If the internal metadata is good, the display is correct regardless of the folder structure.

## Recommended Configuration

### Library Type: "Book"

When creating/editing the Kavita library that points to `/books`, select **Book** (not Comic/Manga). This makes Kavita treat EPUBs/PDFs as books, with grouping by series and chapters.

### Formats that Kavita reads

| Format | Kavita | Calibre-Web (browser) |
|:--------|:------:|:---------------------:|
| EPUB | ✅ | ✅ |
| PDF | ✅ | ✅ |
| MOBI | ❌ | ❌ (needs conversion) |
| CBZ/CBR | ✅ (excellent) | ✅ |
| DJVU | ❌ | ✅ |
| TXT | ❌ | ✅ |

### OPDS — External Reading

Kavita exposes OPDS-PS (with search), better than the basic Calibre-Web OPDS:

```
http://<host>:5000/api/opds/{api_key}
```

**Compatible apps:** Panels (iOS), Chunky (iOS), KOReader (Android/Kobo), Paperback (iOS)

To generate the API Key: Kavita → **User Settings** → **Manage Auth Keys**

## Reading Settings (Reader Settings)

In Kavita Web: ⚙️ **Settings** → **Reader**:

| Setting | Recommendation | Effect |
|:-------------|:-------------|:-------|
| **Reading Direction** | Left to Right | Standard for Western books |
| **Layout Mode** | Paginated (or Scroll on mobile) | Paginated = page flip; Scroll = continuous scrolling |
| **Dark Mode / Theme** | Your choice | User preference |
| **Auto Close** | On | Marks the book as read when the last chapter is closed |

The Kavita reader is superior to Calibre-Web's on mobile and supports extra modes such as double page (tablet) and webtoon.

## Collections and Reading Lists

- **Collections** (`/collections` in the side menu) — organize books by theme regardless of the folder structure. E.g. "Favorites", "Reading Now", "Clássicos".
- **Reading Lists** — ordered lists, like "Ordem de Leitura da Torre Negra".

Both are independent of the Calibre organization and exist only in the Kavita database.

## Automatic Scan After Calibre

Kavita has a complete REST API documented via Swagger.

**Useful endpoints for automation:**

| Endpoint | Method | Use |
|:---------|:-------|:----|
| `/api/Admin/exists` | GET | Check whether the admin has been created |
| `/api/Account/login` | POST | Login (username + password → JWT) |
| `/api/Account/create-auth-key` | POST | Generate the API key |
| `/api/Library` | GET | List libraries |
| `/api/Library/scan-all` | POST | Scan **all** libraries |
| `/api/Library/{id}/scan` | POST | Scan a specific library |
| `/api/Library/create` | POST | Create a library |
| `/api/Library/refresh-metadata` | POST | Update metadata |
| `/api/Series/v2` | GET | List series (paginated) |
| `/api/Series/metadata` | GET | Series metadata |
| `/api/Series/update-metadata` | POST | Update metadata |
| `/api/Upload/series` | POST | Upload a cover for a series |
| `/api/Server/backup-db` | POST | Database backup |
| `/api/Server/check-for-updates` | GET | Check for updates |
| `/api/Health` | GET | Health check (returns "Ok") |

**Authentication:** `x-api-key` header with the generated API key, or JWT via Bearer.

### Practical examples

```bash
# Health check
curl -s http://localhost:5000/api/Health
# → "Ok"

# Login
curl -s -X POST http://localhost:5000/api/Account/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"sua_senha"}'

# Scan all libraries (with API key)
curl -s -X POST http://localhost:5000/api/Library/scan-all \
  -H "x-api-key: SUA_API_KEY"

# List libraries
curl -s http://localhost:5000/api/Library \
  -H "x-api-key: SUA_API_KEY"
```

## Automatic Scan After Calibre

Whenever you add books in Calibre, trigger a scan in Kavita:

```bash
docker exec kavita-api curl -s -X POST http://localhost:5000/api/Library/scan-all \
  -H "x-api-key: $(cat /caminho/api_key.txt)"
```

Or via a post-import script integrated into the Calibre flow.

## Polish in Calibre (Recommended)

Kavita reads the EPUB internal metadata. Use Calibre's **Polish** to embed the metadata:

1. Preferences → Toolbars & menus → Add "Polish books"
2. Select the books → Polish → Options:
   - ✅ Update metadata in book files
   - ✅ Upgrade book internals (EPUB2 → EPUB3)
   - Optional: compress images, remove unused CSS

This ensures Kavita sees the same metadata that Calibre displays.

## Docker Commands

```bash
# Container logs
docker logs kavita

# Access the shell
docker exec -it kavita sh

# Check mounts
docker inspect kavita | grep -A5 Mounts

# Restart
docker restart kavita
```

## References

- [Kavita API Docs](https://www.kavitareader.com/docs/api/)
- [Kavita Wiki - Calibre Integration](https://wiki.kavitareader.com/guides/external-tools/calibre/)
- [OpenAPI Spec](https://raw.githubusercontent.com/Kareadita/Kavita/develop/openapi.json)
