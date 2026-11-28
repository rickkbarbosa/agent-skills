# Standalone book ingest — derived edition

Case: **one** file arrives ready (translated edition, rebuilt EPUB, converted
PDF, facsimile) and needs to enter the library with complete metadata,
cover and correct permissions. Batch import lives in `post-rsync-import.md`;
here it is the single book, and the **order** is what avoids rework.

---

## Mandatory order

### 1. Add the file

```bash
DOCKER_HOST=unix:///var/run/docker.sock docker cp Book.epub calibre-web:/tmp/ingest/book.epub
DOCKER_HOST=unix:///var/run/docker.sock docker exec calibre-web \
  calibredb add /tmp/ingest/book.epub --library-path /books \
    --title "Title: Subtitle" --authors "Author Name" \
    --tags "Translation, Geopolitics" --languages por
# output: "Added book ids: <ID>" — save the ID
```

`--languages por` writes `pt`/`por` in the record; `--tags` accepts a comma-separated list.

### 2. Metadata (before any permission)

```bash
calibredb set_metadata <ID> --library-path /books \
  --field title:"Full Title: With Subtitle"
calibredb set_metadata <ID> --library-path /books \
  --field comments:"<p>Synopsis…</p><p>Second paragraph.</p>"
```

- Include the **subtitle in the title** on the first pass — Calibre derives
  `title_sort` from the title and every later change renames the directory.
- `--field comments:` accepts **HTML** (`<p>`, `<b>`, `<i>`) — use paragraphs
  instead of one giant line.
- `--field pubdate:AAAA-MM-DD` — `add` writes `pubdate` as `0101-01-01`
  when the file has no usable publication date. Fix it here and
  not via SQL: `UPDATE books` fires the `books_update_trg` trigger, which calls
  `title_sort()` and fails in the `sqlite3` CLI (`no such function: title_sort`).
  Then confirm with `SELECT pubdate FROM books WHERE id=<ID>`.
- When the values have quotes, accents and HTML tags, write a Python script,
  copy it with `docker cp` and run it with `docker exec python3`: it removes the three
  quoting layers (ssh → docker → sh) that break the command.

### 3. Resolve the path AFTER the metadata

```sql
SELECT id, path, has_cover FROM books WHERE id = <ID>;
SELECT format, uncompressed_size FROM data WHERE book = <ID>;
```

The `path` **changes with every title change**. Never reuse a path read
before `set_metadata`.

### 4. Fix ownership

```bash
DOCKER_HOST=unix:///var/run/docker.sock docker exec -u root calibre-web \
  chown -R abc:abc "/books/<path>"
```

`calibredb add` runs as **root** and creates the directory as `root:root`. `abc` (UID
1000) can read the 644 file, but cannot **create** the conversion output or
rewrite metadata there — the later symptom is `PermissionError` in Convert
Tasks, days later, with no apparent relation to the import.

### 5. Verify without depending on a UI login

The truth is in the database and the files:

```sql
SELECT b.id, b.title, b.has_cover, length(c.text)
  FROM books b LEFT JOIN comments c ON c.book = b.id WHERE b.id = <ID>;
```

- `has_cover = 1` **and** a `cover.jpg` with size > 0 in the book directory.
- `data.uncompressed_size` matching the file you uploaded.
- Log: `grep -i traceback /config/calibre-web.log` and **look at the timestamp** of each
  occurrence before treating it as a regression — old libraries accumulate
tracebacks from months ago. Look for `PermissionError` / `FileNotFoundError`
  with your operation's date/time.
- `curl -s -o /dev/null -w '%{http_code}' http://localhost:8083/` → `302` (redirect
  to login) is expected, not an error.

---

## Second format in the same record (EPUB + PDF)

`add` registers **one** file. To deliver the book in two formats under the same
ID — without creating a duplicate record — add the second one with `add_format`:

```bash
DOCKER_HOST=unix:///var/run/docker.sock docker cp Book.pdf calibre-web:/tmp/ingest/book.pdf
DOCKER_HOST=unix:///var/run/docker.sock docker exec calibre-web \
  calibredb add_format <ID> /tmp/ingest/book.pdf --library-path /books
# empty output = success; it does not print "Added"
```

- `add_format` **names the file after the record**, not after the name you passed:
  `Title - Author.pdf`, in the same directory as the EPUB.
- The record metadata applies to both formats; do not run `set_metadata`
  again afterwards — the renaming by title returns the directory to `root:root`.
- Check that each `data` row matches the local file size. If
  it matches, it was `add_format`; if one of the sizes belongs to another book, the `<ID>`
  argument was wrong.

## Cleaning dirty source metadata (three layers)

A file that comes from outside (scanned PDF, converted DOC) usually carries junk
metadata: title = the `.doc` name, author = whoever scanned it, `language en`.
Fixing it only in the database leaves the junk visible in any reader that opens the file,
and a future `restore_database` brings it back. The three layers are
independent — none of them fixes the others:

| Layer | Source of truth | How to write |
|:-------|:-----------------|:--------------|
| `metadata.db` | what Calibre-Web shows | `calibredb set_metadata` |
| `metadata.opf` | what `restore_database` reimports | rewrite the file by hand |
| inside the file | what other readers show | `ebook-meta` |

### `set_metadata` does NOT rewrite the `metadata.opf`

After `set_metadata` the directory's OPF still has the old value (the
command writes to the database and the OPF is only rewritten by the GUI, not by the CLI). If the OPF
goes stale, a `restore_database` reimports exactly the junk you just
fixed. Regenerate it keeping the structure Calibre expects:

```python
# write to /tmp on the host, docker cp, and copy as root (see permissions section)
opf = """<?xml version='1.0' encoding='utf-8'?>
<package xmlns="http://www.idpf.org/2007/opf" unique-identifier="uuid_id" version="2.0">
    <metadata xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:opf="http://www.idpf.org/2007/opf">
        <dc:identifier opf:scheme="calibre" id="calibre_id">ID</dc:identifier>
        <dc:identifier opf:scheme="uuid" id="uuid_id">EXISTING-UUID</dc:identifier>
        <dc:title>Title</dc:title>
        <dc:creator opf:file-as="Last, First" opf:role="aut">Author Name</dc:creator>
        <dc:publisher>Publisher</dc:publisher>
        <dc:date>1963-01-01T00:00:00+00:00</dc:date>
        <dc:language>spa</dc:language>
        <dc:description>Synopsis</dc:description>
        <dc:subject>Tag</dc:subject>
        <meta name="calibre:timestamp" content="<already existing>"/>
        <meta name="calibre:title_sort" content="Title"/>
    </metadata>
    <guide><reference type="cover" title="Cover" href="cover.jpg"/></guide>
</package>
"""
```

Preserve the `uuid` and `calibre:timestamp` from the original OPF — they are the record's
identity. **Prefer fixing the existing OPF over rewriting it from scratch**:
replace only what is wrong with a regex over the content read from the container, so
uuid, timestamp and any field you do not know stay intact.

```python
import re
from html import escape

src = open("/tmp/opf_orig.xml", encoding="utf-8").read()
out = re.sub(r"<dc:date>.*?</dc:date>",
             "<dc:date>2025-08-06T00:00:00+00:00</dc:date>", src, flags=re.S)
out = re.sub(r"<dc:description>.*?</dc:description>",
             "<dc:description>" + escape(sinopse_html, quote=False) + "</dc:description>",
             out, flags=re.S)
open("/tmp/metadata_new.opf", "w", encoding="utf-8").write(out)
```

`escape(..., quote=False)` is the right pair for XML element content: it escapes
`&`, `<`, `>` and leaves quotes alone, which is what Calibre writes. Bring the
original with `docker exec calibre-web cat "<path>/metadata.opf" > /tmp/opf_orig.xml`
and validate the result before copying it into the library:
`python3 -c "import xml.etree.ElementTree as ET; ET.parse('<opf>')"`.

### `ebook-meta` writes metadata INSIDE the PDF/EPUB

```bash
docker exec -u root calibre-web cp "/books/<path>/<file>.pdf" /tmp/backup.pdf   # backup
DOCKER_HOST=unix:///var/run/docker.sock docker exec calibre-web \
  ebook-meta "/books/<path>/<file>.pdf" \
    --title "Title" --authors "Author Name" --language spa \
    --publisher "Publisher" --tags "Fiction,Latin American literature"
# confirm what was written
DOCKER_HOST=unix:///var/run/docker.sock docker exec calibre-web \
  ebook-meta "/books/<path>/<file>.pdf" | head -6
```

⚠️ **Rewriting the file changes its size in bytes** → `data.uncompressed_size`
in the database goes stale (it is the only field `set_metadata` does not fix).
Update it with the final file's `os.path.getsize()`.

⚠️ **Confirm the file survived**: `%PDF` header intact and a coherent page
count. Without `pdfinfo` in the container, count in Python:

```python
import re
d = open("/books/<path>/<file>.pdf", "rb").read()
print(len(re.findall(rb'/Type\s*/Page[^s]', d)))
```

If the page count does not match the original, restore the backup in `/tmp`.

## The directory name belongs to Calibre, not to you

Calibre **ascii-fies** the author name when building the path:
`Julio Cortázar` → `Julio Cortazar/<Title> (<ID>)/`. Renaming the folder by hand with
an accent **does not last**: the next `set_metadata` (title or author) recreates the path
from author + title and moves the files back, returning the directory
to `root:root` in the process.

Practical consequence: accept the `path` the database returns and, to consolidate an
author, move the **other** books into the directory Calibre created — never the
other way around. When touching `books.path` by hand, write via Python with
`conn.create_function("title_sort", 1, lambda t: t)` registered **before** the
`UPDATE` (the `books_update_trg` trigger calls `title_sort()`; without that SQLite
fails with `no such function: title_sort`). And confirm no empty directory
was left behind from the old name.

## Write permission: the host user is not `abc`

Writing directly into the library path from the host fails with
`PermissionError`, even when the host user is in the owner's group: the
files are `644` owned by `abc` (UID 1000) and have no group write bit.
A route that works, without widening library permissions:

```bash
# 1. create the file in /tmp on the host (writable), 2. send it to the container,
# 3. copy as root and give the owner back to abc
DOCKER_HOST=unix:///var/run/docker.sock docker cp /tmp/metadata_new.opf calibre-web:/tmp/metadata_new.opf
DOCKER_HOST=unix:///var/run/docker.sock docker exec -u root calibre-web sh -c \
  "cp /tmp/metadata_new.opf '/books/<path>/metadata.opf' && chown abc:abc '/books/<path>/metadata.opf'"
```

A broad `chown -R` on the library is a last resort; prefer returning the owner only on the
file/directory you touched.

## Pitfalls

- **A `calibredb` newer than the library upgrades the schema** when adding
  (`Upgrading database to version N...` on the first command). It is normal and does not
  ask for confirmation. Afterwards, confirm Calibre-Web is still serving
  (`302` at the root, `PRAGMA user_version` with the new number, no new traceback).
  Only consider reverting — with a prior backup — if the UI really stops.
- **Verification does not go through OPDS with a guessed credential.** If Basic Auth
  rejects it, that is about the login, not the book: validate via `metadata.db`,
  which is the source the UI reads. Do not keep trying passwords.
- **The source edition's ISBN in the derived record** is acceptable as a trace, but
  it creates two books with the same `identifier` — if the intent is dedup by ISBN,
  record the source in the synopsis (`comments`) instead of in the identifier.
- **Do not `chown` before the metadata.** The renaming by title recreates the
  directory and the ownership returns to `root`; permission is the **last** step.
- **Cover**: if the source file already has a cover, `add` extracts `cover.jpg`
  by itself and sets `has_cover=1` — do not apply a cover again halfway through the flow.
