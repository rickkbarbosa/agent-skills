# Metadata Cleanup Workflow (Calibre)

> Complete metadata cleanup and enrichment workflow in the Calibre library.

## Phases

### Phase 1: Sanitization (duplicates)
1. Collect the collection via calibredb list --for-machine
2. Group by normalized title (lowercase, no punctuation, no Microsoft Word prefix)
3. Score each copy (real author > complete > more formats)
4. Remove the worst ones via calibredb remove

**Checking for a real duplicate vs a different edition:**

| Signal | Is it a duplicate? |
|-------|:-----------:|
| One author has `(organização)` | ✅ Yes — the one with `(organização)` is the dupe |
| Different publishers | ❌ No — different editions |
| Different ISBNs | ❌ No — different editions |
| Same publisher + ISBN | ✅ Yes — duplicate |
| One ID has a format/file and the other does not | ✅ Yes — the one without a file is the ghost dupe |
| `title_sort` has "Microsoft Word -" and the other does not | ✅ Yes — the one with the residue is the dupe |

### Phase 2: Authors
1. Identify variations via SQLite: `SELECT a.name, COUNT(*) FROM authors a JOIN books_authors_link bal ON a.id=bal.author GROUP BY a.name ORDER BY COUNT(*)`
2. Fix with calibredb set_metadata or a direct SQLite UPDATE

#### Specific corrupted-author patterns

- **`[(organização)]`** — appears in books imported from Microsoft Word where
  the author field was corrupted. E.g.: `Isaac Asimov [(organização)]`.
  Symptom: the same title appears twice, one with a clean author and the other with
  `(organização)`. **The one with `(organização)` is always the disposable copy**.
- **Punctuation variation** — `J. R. R. Tolkien` vs `J.R.R. Tolkien` (without
  spaces). They are the same author, but count separately. Unify to the
  most common format in the collection.
- **Wrong author** — some Asimov books appear with `[Wagner]` instead
  of `[Asimov, Isaac]`. Probably an OCR/import error. Check with
  `show_metadata` + publisher before fixing.
- **"Unknown" / "Desconhecido"** — books with no defined author. Search the
  title on Google Books/Open Library to find the real author.
- **Author is an institution** — e.g. Conselho Nacional de Justiça, Priberam. Create
  the author with the institution's name. `author_sort` should repeat the name.

#### Fixing via SQLite (faster than calibredb for batches)

When calibredb set_metadata fails with "Another calibre program is running"
or UNIQUE constraint, use SQLite directly. The container needs to be running
(sqllite3 works in WAL mode with concurrent reads), but for safe
writes, stop and start the container:

```sql
-- Case 1: author already exists (e.g. Stephen King author_id=2)
-- Just update the link, do not rename
UPDATE books_authors_link SET author = 2 WHERE book = 848;
UPDATE books SET author_sort = 'King, Stephen' WHERE id = 848;

-- Case 2: create a new author
INSERT OR IGNORE INTO authors (name, sort) VALUES ('Henry David Thoreau', 'Thoreau, Henry David');
UPDATE books_authors_link SET author = (SELECT id FROM authors WHERE name = 'Henry David Thoreau') WHERE book = 270;
UPDATE books SET author_sort = 'Thoreau, Henry David' WHERE id = 270;
```

### Phase 3: Titles
Common problems and fixes:
- "Microsoft Word -" prefix: remove via regex
- ALL CAPS: manual Title Case
- Broken encoding (Ca\347a aos Rob\364s): type manually
- File name as title: extract the real title

### Phase 4: Tags

#### 4a. Unify duplicate tags
Many tags exist in multiple variations (Clássico/Classico/Classics,
Ficção Científica/Ficcao Cientifica/Science Fiction). Unify via SQLite:

```sql
-- 1. Remove duplicate links (the book already has the right tag)
DELETE FROM books_tags_link WHERE tag = <wrong_id> AND book IN 
  (SELECT book FROM books_tags_link WHERE tag = <right_id>);
-- 2. Migrate the remaining links
UPDATE books_tags_link SET tag = <right_id> WHERE tag = <wrong_id>;
-- 3. Delete the old tag
DELETE FROM tags WHERE id = <wrong_id>;
```

The DELETE → UPDATE → DELETE order is critical because of the UNIQUE constraint
in `books_tags_link(book, tag)` and the foreign key.

#### 4b. Categorize books without a tag

Faster approach: **batch INSERT OR IGNORE via SQL** instead of
calibredb set_metadata one by one. For 200+ books, the difference is
minutes vs seconds.

1. Find the IDs of untagged books by author:
```sql
SELECT a.name AS author, GROUP_CONCAT(b.id) AS ids, COUNT(*) AS count
FROM books b
JOIN books_authors_link bal ON b.id = bal.book
JOIN authors a ON bal.author = a.id
WHERE b.id NOT IN (SELECT DISTINCT book FROM books_tags_link)
GROUP BY a.name ORDER BY COUNT(*) DESC;
```

2. Build a mapping author → tag IDs:
```sql
-- Tag IDs (query first)
SELECT id, name FROM tags WHERE name IN ('Ficção Científica','Clássico','Terror',...);

-- Apply in batch
INSERT OR IGNORE INTO books_tags_link (book, tag) VALUES
(356,141),(356,263),  -- Asimov: FC + Clássico
(369,141),(369,263),
...;
```

3. Check coverage:
```sql
SELECT COUNT(*) FROM books WHERE id NOT IN (SELECT DISTINCT book FROM books_tags_link);
```

#### 4c. Author → genre mapping (reference)

| Author | Tags |
|-------|------|
| Isaac Asimov, Arthur C. Clarke | Ficção Científica, Clássico |
| Stephen King | Terror, Suspense, Sobrenatural |
| Agatha Christie, Arthur Conan Doyle | Mistério, Policial, Clássico |
| Anne Perry | Mistério, Policial, Histórico |
| J. R. R. Tolkien, George R. R. Martin | Fantasia, Aventura, Clássico/FC |
| Douglas Adams | Ficção Científica, Humor |
| Aldous Huxley, Truman Capote | Ficção, Clássico, Literatura |
| Carlos Drummond de Andrade, João Cabral | Poesia, Literatura Brasileira, Clássico |
| Luís Fernando Veríssimo, Arnaldo Jabor | Humor, Crônica, Literatura |
| William Shakespeare, Oscar Wilde, Voltaire | Clássico, Literatura, Drama/Filosofia |
| Bernard Cornwell | Aventura, Histórico |
| Mario Puzo | Policial, Drama, Clássico |
| Anne Rice, Joe Hill, Edgar Allan Poe | Terror, Sobrenatural |
| Lewis Carroll | Clássico, Fantasia, Literatura Infantil |
| Karl Marx, Nicolau Maquiavel | Filosofia, Política |
| Carl Sagan, Stephen Hawking | Ciência |
| Al Sweigart, Eric Matthes, David Beazley | Tecnologia, Programação |
| Laurentino Gomes | História, Brasil |
| Paulo Coelho, Augusto Cury | Autoajuda, Psicologia |
| Gabriel García Márquez, Mario Vargas Llosa | Literatura, Clássico, Romance |

### Phase 5: Covers
1. Identify books without a cover: `SELECT id, title FROM books WHERE has_cover = 0`
2. Search Google Books via the `gbooks-cover-fix.py` script (uses the vault for the API key)
3. Alternative: Open Library `covers.openlibrary.org/b/id/{id}-L.jpg`
4. Apply: stop container → docker cp → calibredb set_metadata --field cover: → start container

**⚠️ Google Books API**: free quota ~1000 req/day. User-Agent MUST be
`curl/8.12.0` (Mozilla/5.0 gets 503). The quota is shared among all
scripts that use the same key — after ~400-500 real calls (with
retry on 503), the quota is exhausted and everything returns 503 until the next day.

### Phase 6: Metadata (ISBN, Publisher, Year)

Option A — **Open Library API** (stable, headless):
1. Identify the lacking ones: SQL SELECT id FROM books WHERE pubdate < '1901-01-01'
2. Search via Open Library: openlibrary.org/search.json?q={title}+{author}
3. Apply fields: publisher, pubdate (year-01-01), isbn, comments
4. Rate limit: 0.3s per call
5. Coverage: ~30% (better for English books)

Option B — **fetch-ebook-metadata** (native calibre, but unstable in headless):
1. `fetch-ebook-metadata -t "Titulo" -a "Autor" --opf /tmp/meta.opf`
2. `calibredb set_metadata <id> /tmp/meta.opf`
3. See `references/metadata-enrichment.md` for details

Option C — **CW Web UI** (most complete but manual):
- The "Download Metadata" button fills ISBN, publisher, cover, synopsis at once

## Common Pitfalls

### Stop/Start container for writes
When Calibre-Web is running, the `metadata.db` stays locked for
writes via WAL. The cleanest workaround:

```bash
docker stop calibre-web && sleep 1 && docker start calibre-web && sleep 2
# Now SQLite accepts INSERT/UPDATE for ~2-3s before the lock returns
```

For large operations (200+ INSERTs), the SQL script can be copied
into the container and run as a batch:

```bash
docker cp /tmp/script.sql calibre-web:/tmp/script.sql
docker exec calibre-web sh -c "sqlite3 /books/metadata.db < /tmp/script.sql"
```

### has_cover does not persist
set_metadata --field cover:>path often does NOT update has_cover.
SQL UPDATE books SET has_cover=1 can revert. Solution: copy cover.jpg
to the directory + container restart.

### write_file redacts {} as ***
When writing Python dicts via write_file, the {} keys are redacted to ***.
Solution: use TSV (tab-separated) and convert at runtime:
```python
tsv = "Stephen King\tTerror,Suspense\nIsaac Asimov\tFiccao,Classico\n"
TAG_MAP = {}
for line in tsv.strip().split("\n"):
    parts = line.split("\t")
    if len(parts) == 2: TAG_MAP[parts[0]] = parts[1]
```

### --for-machine does not return tags or formats
Use --fields id,tags --separator "|" to include tags in the output, or
query SQLite directly:
```sql
SELECT b.id, b.title, GROUP_CONCAT(t.name) as tags
FROM books b
LEFT JOIN books_tags_link btl ON b.id = btl.book
LEFT JOIN tags t ON btl.tag = t.id
GROUP BY b.id;
```

## Consolidated Data (Jul 2026)

| Metric | Start | End |
|---------|:------:|:-----:|
| Books | 872 | **807** |
| Duplicates removed | — | **66** (61 dedup + 4 Asimov + 1 junk) |
| Books without a tag | ~400 | **0** |
| Distinct tags | 256 | **221** (35 unified/removed) |
| Problem authors | 10+ | **0** |
| Missing covers | ~6 | **2** (IDs 205, 269 — permanently ignored) |
| Covers applied (GB API) | — | **161** |
| ISBNs enriched | ~0 | **362** |
| Junk tags (iOSBooks, Digital Source) | ~30+ | **0** |
