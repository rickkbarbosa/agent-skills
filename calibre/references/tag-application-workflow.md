# Tag Application Workflow (Calibre)

> How to apply and manage tags in batch in the Calibre library.

## Tag Strategy

Tags are organized in two layers:
1. **Genre** (Ficção Científica, Terror, Fantasia, Romance, Mistério, Clássico)
2. **Subcategory** (Programação, Data Science, DevOps, Automação)

## Fast Method: SQLite Batch INSERT

For 200+ books, running calibredb set_metadata one by one is **very slow**
(~5s/book = 15min). The SQLite method takes seconds:

### 1. Find untagged books by author

```sql
SELECT a.name AS author, GROUP_CONCAT(b.id) AS ids, COUNT(*) AS count
FROM books b
JOIN books_authors_link bal ON b.id = bal.book
JOIN authors a ON bal.author = a.id
WHERE b.id NOT IN (SELECT DISTINCT book FROM books_tags_link)
GROUP BY a.name ORDER BY COUNT(*) DESC;
```

### 2. Map the IDs of the target tags

```sql
SELECT id, name FROM tags WHERE name IN (
'Ficção Científica','Clássico','Fantasia','Aventura','Humor',
'Mistério','Policial','História','Histórico',
'Terror','Suspense','Sobrenatural',
'Ficção','Literatura','Drama','Poesia','Crônica',
'Romance','Jovem Adulto','Literatura Brasileira','Literatura Infantil',
'Autoajuda','Biografia','Direito','Técnica',
'Filosofia','Política','Ciência','Tecnologia','Negócios',
'Brasil','Contos','Geral','Religião','Esoterismo'
);
```

### 3. Generate the INSERTs in batch

Build a SQL file with all the INSERT OR IGNORE:

```sql
INSERT OR IGNORE INTO books_tags_link (book, tag) VALUES
-- Stephen King: Horror (264), Suspense (35), Supernatural (290)
(3,264),(3,35),(3,290),
(732,264),(732,35),(732,290),
...
-- Asimov: Science Fiction (141), Classic (263)
(356,141),(356,263),
...
;
```

Copy it into the container and run it:

```bash
docker cp /tmp/tags.sql calibre-web:/tmp/tags.sql
docker exec calibre-web sh -c "sqlite3 /books/metadata.db < /tmp/tags.sql"
```

### 4. Check coverage

```sql
SELECT COUNT(*) FROM books WHERE id NOT IN (SELECT DISTINCT book FROM books_tags_link);
```

## Alternative Method: calibredb (for a few books)

```bash
docker exec calibre-web calibredb set_metadata --library-path /books <id> \
  --field tags:"Science Fiction, Classic"
```

## Merge Duplicate Tags

Before applying new tags, merge variations that already exist:

```sql
-- 1. Remove links where the book already has the right tag (avoids UNIQUE violation)
DELETE FROM books_tags_link WHERE tag = <wrong_id> AND book IN 
  (SELECT book FROM books_tags_link WHERE tag = <right_id>);
-- 2. Migrate the remaining links
UPDATE books_tags_link SET tag = <right_id> WHERE tag = <wrong_id>;
-- 3. Delete the old tag
DELETE FROM tags WHERE id = <wrong_id>;
```

Examples of common merges:
| Wrong tag | Right tag |
|------------|-----------|
| Classico | Clássico |
| Classics | Clássico |
| Ficcao Cientifica | Ficção Científica |
| Science Fiction | Ficção Científica |
| Misterio | Mistério |
| Mystery & Detective | Mistério |
| Self-Help | Autoajuda |
| Auto-ajuda | Autoajuda |
| Programacao | Programação |
| Programming | Programação |
| Historia | História |
| Historical | História |
| Thrillers | Suspense |
| Fiction | Ficção |
| Fantasy | Fantasia |
| Computers | Tecnologia |
| Literary | Literatura |
| General | Geral |
| Poetry | Poesia |
| Psychology | Psicologia |

## Clean Junk Tags

Source tags (Digital Source, iOSBooks, etc.) should be removed:

```sql
DELETE FROM books_tags_link WHERE tag IN (
  SELECT id FROM tags WHERE name LIKE '%Digital Source%'
  OR name LIKE '%iOSBooks%' OR name LIKE '%http://%'
);
DELETE FROM tags WHERE id NOT IN (SELECT DISTINCT tag FROM books_tags_link);
```

**Careful:** books that have ONLY junk tags lose all their tags. For those,
removing is correct — they then go into the per-author categorization.

## Author → Genre Mapping (consolidated reference)

See `references/metadata-cleanup-workflow.md` — section "Fase 4c" for the
complete mapping of ~60 authors.

Shortcut for authors with only 1 book: check the title on Google Books or
Open Library and apply the most obvious tag (e.g. Python → Tecnologia/Programação,
poetry → Poesia/Literatura Brasileira).

## Verification

```sql
-- Most used top tags
SELECT t.name, COUNT(*) as qtd
FROM tags t JOIN books_tags_link btl ON t.id = btl.tag
GROUP BY t.name ORDER BY qtd DESC LIMIT 20;

-- Total count
SELECT COUNT(*) FROM books WHERE id NOT IN (SELECT DISTINCT book FROM books_tags_link);
```

## Calibre Web — Performance Note

For batch operations in SQLite, the `INSERT OR IGNORE` command with multiple
VALUES is hundreds of times faster than individual calibredb set_metadata.
Use SQLite for bulk, calibredb for spot adjustments.
