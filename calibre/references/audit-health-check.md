# Integrity Audit — Calibre

> Complete workflow to generate a library health report,
> detect anomalies and present a consolidated summary to the user.
> Emerged from a real audit where 65% of the collection (528/808) were
> metadata-only.

## Trigger

Use this workflow when the user asks for:
- "progress report"
- "how is the library doing?"
- "audit Calibre"
- "check the overall state"
- "cleanup summary"

Or when you need a checkpoint before starting a destructive
operation (removing duplicates, migrating tags, etc.).

## Prerequisites

- Docker socket accessible (`docker -H unix:///var/run/docker.sock`)
- `calibre-web` container running
- `calibredb` working inside the container

### Remote access (via SSH)

When Calibre runs on another server, use SSH + docker exec:

```bash
ssh -i /caminho/id_rsa usuario@SERVIDOR \
  "docker exec calibre-web COMANDO"
```

**Library location on the host:** check with `docker inspect`:

```bash
ssh servidor "docker inspect calibre-web" | python3 -c '
import json,sys
d = json.load(sys.stdin)[0]
for m in d.get("Mounts", []):
    print(f"{m.get(\"Source\")} -> {m.get(\"Destination\")}")
'
```

This reveals the real bind mount (e.g. `<library-root> -> /books`),
useful for checking directories on disk that do not appear inside the container.

## Audit Flow

```
1. Count the whole collection
         │
         ▼
2. Verify previous fixes (if any)
         │  - Specific authors
         │  - Clean titles
         │  - Prefixes removed
         ▼
3. Detect anomalies
         │  - Metadata-only (no format)
         │  - Duplicates by normalized title
         │  - Corrupted author sort
         │  - Cover coverage
         │  - Orphan / inconsistent tags
         ▼
4. Present an organized report
         │  - ✅ Done
         │  - 🚧 Partial
         │  - 🔴 Problems found
         ▼
5. Suggest next steps (ordered by impact)
```

## Audit Commands

### 1. Total count

```bash
docker -H unix:///var/run/docker.sock exec calibre-web \
  calibredb list --library-path /books --for-machine 2>&1 \
  | python3 -c "import json,sys; print(f'Total: {len(json.load(sys.stdin))} books')"
```

### 2. Books without a format (metadata-only)

```bash
docker -H unix:///var/run/docker.sock exec calibre-web sh -c "
sqlite3 /books/metadata.db '
SELECT COUNT(*) FROM books;
SELECT COUNT(DISTINCT book) FROM data;
'
"
```

If `COUNT(*)` >> `COUNT(DISTINCT book)`, the difference is books
with no ebook file at all. Real example: 808 vs 280.

To list the biggest authors and see whether the problem is concentrated:

```bash
docker -H unix:///var/run/docker.sock exec calibre-web sh -c "
sqlite3 /books/metadata.db '
SELECT a.name, COUNT(DISTINCT bal.book) AS total,
       COUNT(DISTINCT d.book) AS with_file
FROM authors a
LEFT JOIN books_authors_link bal ON a.id = bal.author
LEFT JOIN data d ON bal.book = d.book
GROUP BY a.id
ORDER BY total DESC
LIMIT 15;
'
"
```

### 3. Format distribution

```bash
docker -H unix:///var/run/docker.sock exec calibre-web sh -c "
sqlite3 /books/metadata.db '
SELECT format, COUNT(DISTINCT book) FROM data
GROUP BY format ORDER BY COUNT(DISTINCT book) DESC;
'
"
```

### 4. Duplicates by normalized title

```bash
docker -H unix:///var/run/docker.sock exec calibre-web \
  calibredb list --library-path /books --for-machine 2>&1 \
  | python3 -c "
import json, sys, re
from collections import Counter

data = json.load(sys.stdin)

def normalize(t):
    t = t.lower().strip()
    t = re.sub(r'[^a-z0-9\s]', '', t)
    t = re.sub(r'\s+', ' ', t).strip()
    return t

title_norm = Counter()
for b in data:
    title_norm[normalize(b['title'])] += 1

dups = {t: c for t, c in title_norm.items() if c > 1}
print(f'{len(dups)} possible duplicate groups:')
for t, c in sorted(dups.items(), key=lambda x: -x[1]):
    books = [b for b in data if normalize(b['title']) == t]
    for b in books:
        print(f'  ID {b[\"id\"]:>3}: \"{b[\"title\"]}\" — {b[\"authors\"]}')
"
```

### 5. Corrupted author sort

Check the first N books of the main authors:

```bash
docker -H unix:///var/run/docker.sock exec calibre-web \
  calibredb show_metadata --library-path /books <ID> \
  | grep -E "^(Title|Author)"
```

Signs of corruption:
- `[Eu, Robô]` instead of `[Asimov, Isaac]` (title in the sort)
- `[King, Stepehn]` (typo)
- `[J.R.R. Tolkien]` vs `[J. R. R. Tolkien]` (inconsistency)

To detect in bulk:

```bash
docker -H unix:///var/run/docker.sock exec calibre-web sh -c "
sqlite3 /books/metadata.db '
SELECT b.id, b.title, a.name, a.sort
FROM books b
JOIN books_authors_link bal ON b.id = bal.book
JOIN authors a ON bal.author = a.id
LIMIT 20;
'
"
```

Compare `name` with `sort` — if `sort` contains a comma or a book title,
it is corrupted.

### 6. Missing covers

```bash
docker -H unix:///var/run/docker.sock exec calibre-web sh -c "
sqlite3 /books/metadata.db 'SELECT COUNT(*) FROM books WHERE has_cover = 0;'
"
```

**Zero-byte files cause "no cover" indirectly**: books with `has_cover=0`
often have the file on disk but with **0 bytes**. `calibredb` cannot
generate a thumbnail or cover from an empty file. The cross-check:

```bash
# List empty files that correspond to books without a cover
find <library-root> -name "*.pdf" -size 0 2>/dev/null
find <library-root> -name "*.epub" -size 0 2>/dev/null
find <library-root> -name "*.mobi" -size 0 2>/dev/null
```

These books will **never have a cover** unless the original file is
put back. The best is to flag them as "requires manual re-import" in the
final report.

### 7. Main authors (distribution)

```bash
docker -H unix:///var/run/docker.sock exec calibre-web \
  calibredb list --library-path /books --for-machine \
  | python3 -c "
import json, sys
from collections import Counter

data = json.load(sys.stdin)
author_counts = Counter(b['authors'] for b in data)
for author, count in author_counts.most_common(15):
    print(f'{count:3d} — {author}')
"
```

---

## Advanced Audit — Direct SQL Search

For a complete audit that `calibredb list --for-machine` does not
cover (tags, ISBN, formats, has_cover), use SQLite directly on the database.

### Comprehensive SQL script (single call)

```sql
-- Copy and paste into docker exec sqlite3
SELECT 'TOTAL', COUNT(*) FROM books;
SELECT 'COM_CAPA', COUNT(*) FROM books WHERE has_cover=1;
SELECT 'SEM_CAPA', COUNT(*) FROM books WHERE has_cover=0;
SELECT 'SEM_ISBN', COUNT(*) FROM books b WHERE NOT EXISTS
  (SELECT 1 FROM identifiers i WHERE i.book=b.id AND i.type='isbn');
SELECT 'SEM_FORMATO', COUNT(*) FROM books b WHERE NOT EXISTS
  (SELECT 1 FROM data d WHERE d.book=b.id);
SELECT 'SEM_TAGS', COUNT(*) FROM books b WHERE NOT EXISTS
  (SELECT 1 FROM books_tags_link tl WHERE tl.book=b.id);
SELECT 'TOTAL_TAGS', COUNT(DISTINCT tag) FROM books_tags_link;
SELECT 'TOTAL_AUTORES', COUNT(DISTINCT author_sort) FROM books;
SELECT 'TOTAL_IDIOMAS', COUNT(DISTINCT lang_code) FROM languages;
```

### Detecting duplicates (exact title + author)

```sql
SELECT b1.title, b1.author_sort, b1.id, b2.id
FROM books b1
JOIN books b2 ON b1.title=b2.title AND b1.author_sort=b2.author_sort AND b1.id<b2.id;
```

Alternative with details (path, cover):
```sql
SELECT b.id, b.title, b.author_sort, b.path, b.has_cover
FROM books b
WHERE b.id IN (<LIST OF ALL DUPLICATE IDs>);
```

### The "Iterate" pattern: ghosts mask duplicates

Removing ghosts (books without a file) can **reveal new duplicates**
that were previously masked. Real example:

1. There were 3 copies of "Rei Lear" (IDs 39, 415, 867) — but 867 was a ghost
2. After removing ghost 867, the 39↔415 duplicate became visible
3. The second pass removed the MOBI (39) and kept the EPUB (415)

**Recommended workflow:**

```
1st audit → finds ghosts + duplicates
Remove ghosts (which may also be duplicates)
2nd audit → detects newly exposed duplicates
Remove duplicates (with a file), picking the best format
3rd audit → confirms it is clean
```

### Decision: ghost × duplicate × both

| Scenario | Example | Decision |
|:--------|:--------|:--------|
| Ghost only, no duplicate | Poe, 658 | Remove ghost |
| Ghost + duplicate with real file | Poirot 387 (ghost) + 522 (real) | Remove ghost, keep real |
| Ghost + ghost (both without a file) | Cavaleiro Trevas 592+714 | Remove both |
| Duplicate with a file (2+ real) | Rei Lear 39 (MOBI) + 415 (EPUB) | Keep the best format (EPUB > MOBI) |

**Preferred format criterion**: EPUB > PDF > MOBI > DOC.
Check the files on disk before deciding:

```bash
for id in ID1 ID2; do
  d=$(find "<library-root>" -maxdepth 2 -type d -name "*($id)" 2>/dev/null)
  echo "--- ID $id ---"
  ls -la "$d/" 2>/dev/null | grep -v '^total'
done
```

### Detecting ghosts (in the database but without a file on disk)

```bash
# Via SQLite: books without a format
sqlite3 /books/metadata.db '
  SELECT b.id, b.title, b.author_sort, b.path
  FROM books b WHERE NOT EXISTS (SELECT 1 FROM data d WHERE d.book=b.id);
'

# On the remote host: check whether the directory really has files
for id in ID1 ID2 ID3; do
  d=$(find "<library-root>" -maxdepth 2 -type d -name "*($id)" 2>/dev/null)
  echo "ID $id: $d"
  if [ -n "$d" ]; then
    files=$(ls "$d/" 2>/dev/null | grep -v 'cover.jpg\|metadata.opf\|^\.' | wc -l)
    echo "  → $files book files"
  fi
done
```

### Detecting empty files (0 bytes)

After `restore_database`, some PDFs may have ended up with 0 bytes:

```bash
# On the host, where /books is mounted
find <library-root> -name "*.pdf" -size 0 2>/dev/null
find <library-root> -name "*.epub" -size 0 2>/dev/null
# etc.
```

### Detecting author inconsistencies

Authors with a similar name but different spelling (e.g. Edgar Alan vs Edgar Allan):

```sql
SELECT b.id, b.title, b.author_sort
FROM books b
WHERE b.author_sort LIKE '%Poe%';  -- adjust the LIKE to the suspect author
```

Combine it with a filesystem search to check the actual variation:

```bash
find <library-root> -maxdepth 1 -type d -iname "*poe*"
```

### Single command for a complete audit

For remote environments via SSH, a single call that returns all metrics:

```bash
ssh servidor "docker exec calibre-web sqlite3 /books/metadata.db '
  SELECT \"TOTAL\", COUNT(*) FROM books;
  SELECT \"COM_CAPA\", COUNT(*) FROM books WHERE has_cover=1;
  SELECT \"SEM_CAPA\", COUNT(*) FROM books WHERE has_cover=0;
  SELECT \"SEM_ISBN\", COUNT(*) FROM books b WHERE NOT EXISTS
    (SELECT 1 FROM identifiers i WHERE i.book=b.id AND i.type=\"isbn\");
  SELECT \"SEM_FORMATO\", COUNT(*) FROM books b WHERE NOT EXISTS
    (SELECT 1 FROM data d WHERE d.book=b.id);
  SELECT \"SEM_TAGS\", COUNT(*) FROM books b WHERE NOT EXISTS
    (SELECT 1 FROM books_tags_link tl WHERE tl.book=b.id);
  SELECT \"TOTAL_AUTORES\", COUNT(DISTINCT author_sort) FROM books;
'"
```

### Presenting the consolidated report

After collecting the metrics, build a structured report with:

1. **General Metrics** — table with Total, With cover, Without cover, ISBN, etc.
2. **Identified Ghosts** — IDs, titles, and whether they have a duplicate with a real file
3. **Confirmed Duplicates** — pairs with IDs, indicating which to keep (keep → remove)
4. **Empty Files** — 0 bytes that will never have a cover
5. **Inconsistencies** — authors with divergent spelling
6. **Recommended Actions** — ordered by impact (remove ghosts first)

Output format (Telegram MD):

```
## Metrics   | Value
Total        | 238
With cover   | 236
...
### ❌ Recommended Actions
1. Remove X ghosts
2. Fix author Y
3. ...
```

### 8. Spot check of previous fixes

When the user reports that certain fixes have already been made, check:

```bash
# Example: "Microsoft Word -" removed from titles
docker -H unix:///var/run/docker.sock exec calibre-web \
  calibredb list --library-path /books --for-machine \
  | python3 -c "
import json, sys
data = json.load(sys.stdin)
issues = [b for b in data if 'microsoft word' in b['title'].lower()]
print(f'{len(issues)} remanescentes:')
for b in issues:
    print(f'  ID {b[\"id\"]}: \"{b[\"title\"]}\"')
"
```

```bash
# Example: fully UPPERCASE titles
docker -H unix:///var/run/docker.sock exec calibre-web \
  calibredb list --library-path /books --for-machine \
  | python3 -c "
import json, sys
data = json.load(sys.stdin)
issues = [b for b in data if len(b['title']) > 3
          and b['title'] == b['title'].upper()
          and any(c.isalpha() for c in b['title'])]
print(f'{len(issues)} remaining ALLCAPS titles:')
for b in issues:
    print(f'  ID {b[\"id\"]}: \"{b[\"title\"]}\"')
"
```

## Report Presentation

Recommended format: table + bullet points, natural Portuguese.

### "Done" section (✅)
Items that were checked and are OK. Ex:
- 61 duplicates removed
- Authors Tolkien, King, Asimov fixed
- "Microsoft Word -" prefix at zero

### "Problems Found" section (🔴)
Anomalies with impact. Ex:
- 528 books without a format (65%)
- 14 residual duplicate groups
- 2 corrupted author sorts

### "Not started" section (❌)
Tasks from the original plan still pending. Ex:
- Tags
- Covers

### Suggested Next Steps
Ordered by impact vs effort. Residual duplicates first
(5 min, medium impact), metadata-only investigation afterwards (it determines
whether the library has 808 or 280 real books).

## Example Output

```
## 📊 Progress Report

| Metric | Value |
|---|---|
| Total books | 808 |
| With a format | 280 (35%) |
| Metadata only | 528 (65%) |
| With a cover | 806 (99.8%) |

### ✅ Completed
- 61 duplicates removed
- Authors Tolkien, King, Asimov fixed
- 39 "Microsoft Word -" titles cleaned
- 24 ALLCAPS titles normalized

### 🔴 Problems
- 528 books without a file (65% of the collection)
- 14 residual duplicate groups (28 books)
- 2 corrupted author sorts

### ❌ Not started
- Tags
- Covers (only 2 missing — low priority)
```
