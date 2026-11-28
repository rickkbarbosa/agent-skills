# SQLite Metadata Operations — Calibre

Schema of the relevant `metadata.db` tables for direct operations when
`calibredb` cannot write (lock, unsupported field).

## Schema of the main tables

```sql
-- Books
CREATE TABLE books (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL DEFAULT 'Unknown',
    sort TEXT,                          -- title normalized for sorting
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    pubdate TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    series_index REAL DEFAULT 1.0,
    author_sort TEXT,                   -- "Sobrenome, Nome"
    path TEXT NOT NULL DEFAULT "",       -- folder relative to the library: "Author/Book (id)"
    uuid TEXT,
    has_cover BOOL DEFAULT 0,
    last_modified TIMESTAMP NOT NULL DEFAULT "2000-01-01 00:00:00+00:00"
);

-- Authors
CREATE TABLE authors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,           -- "Stephen King"
    sort TEXT                            -- "King, Stephen"
);

-- Book ↔ author link (N:N)
CREATE TABLE books_authors_link (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    book INTEGER NOT NULL,
    author INTEGER NOT NULL,
    UNIQUE(book, author)
);

-- Tags
CREATE TABLE tags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);

-- Book ↔ tag link (N:N)
CREATE TABLE books_tags_link (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    book INTEGER NOT NULL,
    tag INTEGER NOT NULL,
    UNIQUE(book, tag)
);

-- Identifiers (ISBN, ASIN, Google ID, etc.)
CREATE TABLE identifiers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    book INTEGER NOT NULL,
    type TEXT NOT NULL,                  -- 'isbn', 'mobi-asin', 'google', 'amazon'
    val TEXT NOT NULL,
    UNIQUE(book, type)
);

-- Synopsis/comment
CREATE TABLE comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    book INTEGER NOT NULL,
    text TEXT NOT NULL
);
```

## Recipes

### 1. Change a book's author (author already exists)

When the target author is already registered (e.g. Stephen King = author_id 2):

```sql
-- Update the link
UPDATE books_authors_link SET author = 2 WHERE book = 848;
-- Update the sort (⚠️ This FAILS via direct SQL — title_sort() trigger unavailable)
-- Use calibredb set_metadata --field authors: to update author_sort
```

### 2. Change a book's author (new author)

```sql
-- Create the author
INSERT OR IGNORE INTO authors (name, sort) VALUES ('Henry David Thoreau', 'Thoreau, Henry David');
-- Link
UPDATE books_authors_link SET author = (SELECT id FROM authors WHERE name = 'Henry David Thoreau')
WHERE book = 270;
-- Sort (⚠️ use calibredb --field authors: — direct SQL fails with title_sort())
```

### 3. Set the ISBN

```sql
INSERT OR REPLACE INTO identifiers (book, type, val) VALUES (357, 'isbn', '9788573027246');
```

### 4. Remove all tags from a book

```sql
DELETE FROM books_tags_link WHERE book = 177;
```

### 5. List a book's tags

```sql
SELECT t.name FROM tags t
JOIN books_tags_link btl ON t.id = btl.tag
WHERE btl.book = 177;
```

### 6. Find an author's author_id

```sql
SELECT id, name FROM authors WHERE name LIKE '%Stephen King%';
```

### 7. Books without tags

```sql
SELECT id, title FROM books WHERE id NOT IN (SELECT DISTINCT book FROM books_tags_link);
```

### 8. Books without a cover

```sql
SELECT id, title FROM books WHERE has_cover = 0;
```

### 9. Books whose tags are all junk

```sql
SELECT DISTINCT btl.book
FROM books_tags_link btl
JOIN tags t ON btl.tag = t.id
WHERE t.name IN ('o(O_O)o', '_', '.', 'www.iOSBooks.com.br')
AND btl.book NOT IN (
    SELECT btl2.book FROM books_tags_link btl2
    JOIN tags t2 ON btl2.tag = t2.id
    WHERE t2.name NOT IN ('o(O_O)o', '_', '.', 'www.iOSBooks.com.br')
);
```

### 10. Count by author

```sql
SELECT a.name, COUNT(*) as qtd FROM authors a
JOIN books_authors_link bal ON a.id = bal.author
GROUP BY a.id ORDER BY qtd DESC;
```

## Container lifecycle

Calibre-Web keeps `metadata.db` locked while it is active. To
write via SQLite without the lock:

1. `docker stop calibre-web` — releases the lock
2. `sleep 2`
3. `docker start calibre-web` — the container starts, the app has not opened the DB yet
4. `sleep 2` — a window of ~2-3s before the app locks the database
5. Run SQLite quickly
6. If it fails with `database is locked (5)`, repeat the cycle

**Note**: a stopped container does not accept `docker exec` — it must be
running to execute commands, but then Calibre-Web may already have locked
the database. The timing of `sleep 2` between start and exec is critical.
