# Cover Audit — DB vs Filesystem

> `has_cover=1` in the database **does not mean** that `cover.jpg` exists on disk.
> `calibredb set_metadata --field cover:` sets the flag even when it
> cannot write the file.

## Real Numbers (Jul/2026 Audit)

In a library of 280 books after cleaning ghost records:

- **181/280** with `has_cover=1` AND a valid `cover.jpg` on disk
- **96/280** with `has_cover=1` but `cover.jpg` missing or 0 bytes
- **3/280** without `has_cover` (never had a cover)

That is, **35% of the books** have the flag set but no real cover.
`set_metadata --field cover:` was the culprit — it sets the flag even
when it cannot write the file (e.g. permission, invalid path,
temporary file removed before the copy).

## Correct Workflow

1. Apply the cover via `calibredb set_metadata --field cover:/tmp/cover.jpg`
2. **Verify immediately**: `ls -la "/books/$path/cover.jpg"`
3. If the file does not exist or has 0 bytes, copy it manually:
   ```bash
   docker cp /tmp/cover.jpg calibre-web:/books/$path/cover.jpg
   ```
4. Run `embed_metadata` to propagate to the EPUB/MOBI files

```python
import os, sqlite3

conn = sqlite3.connect('/books/metadata.db')
c = conn.cursor()
c.execute('SELECT id, path FROM books WHERE has_cover = 1')

broken = []
ok = 0
for bid, path in c.fetchall():
    cover = f'/books/{path}/cover.jpg'
    if not os.path.exists(cover):
        broken.append((bid, 'ausente'))
    else:
        size = os.path.getsize(cover)
        if size < 100:
            broken.append((bid, f'invalido ({size}b)'))
        else:
            ok += 1

print(f'With has_cover=1: {ok + len(broken)}')
print(f'cover.jpg OK:    {ok}')
print(f'cover.jpg BROKEN: {len(broken)}')
for bid, reason in broken:
    c.execute('SELECT title FROM books WHERE id = ?', (bid,))
    title = c.fetchone()[0][:50]
    print(f'  [{bid}] {title} — {reason}')

conn.close()
```

## Reset has_cover for the broken ones

```python
for bid, reason in broken:
    c.execute('UPDATE books SET has_cover = 0 WHERE id = ?', (bid,))
conn.commit()
```

## Remove missing/invalid cover.jpg

Script to delete problematic cover.jpg files and reset the flag via Python:

```bash
docker exec calibre-web python3 << 'EOF'
import os, sqlite3
conn = sqlite3.connect('/books/metadata.db')
c = conn.cursor()
c.execute('SELECT id, path FROM books WHERE has_cover = 1')
fixed = 0
for bid, path in c.fetchall():
    cover = f'/books/{path}/cover.jpg'
    if not os.path.exists(cover) or os.path.getsize(cover) < 100:
        c.execute('UPDATE books SET has_cover = 0 WHERE id = ?', (bid,))
        fixed += 1
conn.commit()
conn.close()
print(f'{fixed} livros corrigidos (has_cover=1 -> 0)')
EOF
```

⚠️ The container's sqlite3 CLI has a custom `title_sort` function that blocks
a direct UPDATE via shell. Use Python or stop the container first.
