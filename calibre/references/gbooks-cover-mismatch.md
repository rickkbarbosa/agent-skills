# Google Books — Cover Mismatch Detection

> After a Google Books enrichment batch, some covers may belong to the **wrong
> book**. Google Books sometimes returns the cover of an **anthology/volume**
> instead of the individual short story/work.

## Why it happens

For **short stories, essays or chapters** that belong to an anthology, Google
Books often returns the entire anthology instead of the individual work.

**Real example (Stephen King):** 6 different short stories received the same ISBN
9788554510794 and the same cover (37898 bytes) — all assigned to the anthology
"A Incendiária / O Nevoeiro" instead of the individual short stories.

## Alarm Symptoms

| Indicator | What it means |
|:----------|:----------------|
| **Same ISBN** on 2+ different books | GB returned a single volume for several searches |
| **Same byte size** in the cover (<5% variance) | Same image downloaded for different books |
| **Very small covers** (<3000 bytes) | Placeholder/icon, not a real cover |
| **GB title** does not match the Calibre title | Wrong volume returned |

## How to detect

### Duplicate ISBNs in SQLite
```sql
SELECT i.val AS isbn, COUNT(DISTINCT i.book) AS qtd, GROUP_CONCAT(b.id) AS ids
FROM identifiers i JOIN books b ON b.id = i.book
WHERE i.type = 'isbn' GROUP BY i.val HAVING COUNT(DISTINCT i.book) > 1;
```

### Covers with the same byte size
```bash
cat /tmp/gbooks-progress.log | grep -oP 'OK \(\d+ bytes\)' | sort | uniq -c | sort -rn | head -10
```

## How to fix

### Remove incorrect ISBN
```sql
DELETE FROM identifiers WHERE book = <wrong_author_id> AND type = 'isbn';
```

### Remove incorrect cover
Removing `cover.jpg` from disk **does not update `has_cover`** in the database.
Use Python via the calibre API:
```python
from calibre.library import db
lib = db('/books')
mi = lib.get_metadata(book_id)
lib.set_metadata(book_id, mi, cover=None)
```
Or accept that `has_cover=1` remains until the next Calibre Web scan.

## Prevention
1. Increase the delay to reduce 503s (which force low-quality results)
2. Filter by `volume_title` in the script — discard if the GB title ≠ expected title
3. Review prolific authors (Stephen King, Asimov, Christie) after each batch
