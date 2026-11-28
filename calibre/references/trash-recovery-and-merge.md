# Trash Recovery & Author Directory Merge

> Real case: restore 78 books from `.caltrash` and clean 362 author
> directories with 1480 subdirectories (544 ghosts, 205 duplicates).

## Scenario

Server A (<host>): clean Calibre-Web library (226 → 303 books after restore)
Server B (<source-host>): pre-normalization version — same base but with clutter.

## Phase 1: Analysis of `.caltrash`

```python
import os, re

base = '<library-root>'
trash = os.path.join(base, '.caltrash', 'b')

# Total in trash
len(os.listdir(trash))

# Books with real files (not ghosts)
trash_with_files = []
for entry in os.listdir(trash):
    tpath = os.path.join(trash, entry)
    if not os.path.isdir(tpath): continue
    files = [f for f in os.listdir(tpath) if os.path.isfile(os.path.join(tpath, f))]
    files = [f for f in files if f not in ('cover.jpg','metadata.opf','metadata.opf.orig')]
    files = [f for f in files if os.path.getsize(os.path.join(tpath, f)) > 0]
    if files:
        trash_with_files.append({'id': int(entry), 'files': files, 'path': tpath})

# Compare with current library (via SQLite)
result = subprocess.run(
    ['docker','exec','calibre-web','sqlite3','/books/metadata.db',
     'SELECT id, title, author_sort FROM books;'],
    capture_output=True, text=True)

current = {}
for line in result.stdout.strip().split('\n'):
    parts = line.split('|', 2)
    if len(parts) == 3:
        key = parts[1].strip().lower()
        current[key] = {'id': int(parts[0]), 'title': parts[1], 'author': parts[2]}

# Read the OPF of each book in trash and compare with current
new_books = []
for tb in trash_with_files:
    opf_path = os.path.join(tb['path'], 'metadata.opf')
    with open(opf_path) as f:
        content = f.read()
    m = re.search(r'<dc:title[^>]*>(.*?)</dc:title>', content, re.I|re.DOTALL)
    if not m: continue
    title = m.group(1).strip().replace('&amp;','&')
    key = title.lower().strip()
    if key not in current:
        new_books.append(tb)
```

## Phase 2: Restore from `.caltrash`

Use `docker exec -u root` to copy (files belong to `rickk`):

```python
import subprocess

staging = '/books/_restore_staging'
lib = '/books/'
trash = '/books/.caltrash/b'

subprocess.run(['docker','exec','-u','root','calibre-web','mkdir','-p',staging])

for tid in restore_ids:
    # 1. Copy from trash to staging (as root)
    subprocess.run(['docker','exec','-u','root','calibre-web',
        'cp','-a', f'{trash}/{tid}', staging])

    # 2. Add to Calibre
    subprocess.run(['docker','exec','calibre-web',
        'calibredb','add', f'{staging}/{tid}',
        '--with-library', lib, '--automerge', 'ignore'])

    # 3. Clean up
    subprocess.run(['docker','exec','-u','root','calibre-web',
        'rm','-rf', f'{trash}/{tid}', f'{staging}/{tid}'])

subprocess.run(['docker','exec','-u','root','calibre-web',
    'rm','-rf', staging])
```

### ⚠️ Known pitfall

`calibredb add` can create duplicates (a good entry + a ghost) when
it finds the file + OPF. Always check after the restore:

```sql
SELECT id, title FROM books
WHERE NOT EXISTS (SELECT 1 FROM data d WHERE d.book=books.id)
  AND id > 860;
```

Remove the ghosts and keep the copies that have a file.

## Phase 3: Author Dir Merge (Server B)

For the pre-normalization server with 362 author dirs and 1480 subdirectories:

```python
import os, re, shutil

base = '<library-root>'

def has_actual_books(bpath):
    """True if the directory has at least one non-empty ebook file."""
    for f in os.listdir(bpath):
        fpath = os.path.join(bpath, f)
        if os.path.isfile(fpath) and f not in ('cover.jpg','metadata.opf','metadata.opf.orig'):
            if os.path.getsize(fpath) > 0:
                return True
    return False

# 3A: Remove ghosts
for author in os.listdir(base):
    apath = os.path.join(base, author)
    if not os.path.isdir(apath): continue
    for entry in os.listdir(apath):
        bpath = os.path.join(apath, entry)
        if not os.path.isdir(bpath): continue
        if not has_actual_books(bpath):
            shutil.rmtree(bpath)

# 3B: Remove duplicates within the same author
for author in os.listdir(base):
    apath = os.path.join(base, author)
    if not os.path.isdir(apath): continue
    book_map = {}
    for entry in os.listdir(apath):
        bpath = os.path.join(apath, entry)
        if not os.path.isdir(bpath): continue
        m = re.match(r'^(.+?)\((\d+)\)\s*$', entry)
        title = m.group(1).strip().lower() if m else entry.lower()
        files = [...files with size > 0...]
        if not files: continue
        book_map.setdefault(title, []).append({
            'entry': entry, 'path': bpath,
            'total_size': sum(os.path.getsize(os.path.join(bpath,f)) for f in files)
        })
    for title, copies in book_map.items():
        if len(copies) > 1:
            copies.sort(key=lambda x: x['total_size'], reverse=True)
            for remove in copies[1:]:
                shutil.rmtree(remove['path'])

# 3C: Merge variant author dirs
author_merges = [
    ('George R. R. Martin', 'George R.R. Martin'),
    ('J. R. R. Tolkien', 'J.R.R Tolkien'),
    ('J. R. R. Tolkien', 'J.R.R. Tolkien'),
    ('Arthur C. Clarke', 'Arthur C. Clark'),
    ('StephenKing', 'Stepehn King'),
    ('William Gibson', 'Gibson, K. William'),
    ('Millar, Mark', 'Mark Millar'),
    # ... more pairs
]

for keep, remove in author_merges:
    keep_path = os.path.join(base, keep)
    remove_path = os.path.join(base, remove)
    if not os.path.isdir(remove_path): continue
    if not os.path.isdir(keep_path):
        os.rename(remove_path, keep_path)
        continue
    for book in os.listdir(remove_path):
        src = os.path.join(remove_path, book)
        dst = os.path.join(keep_path, book)
        if not os.path.isdir(src): continue
        if os.path.exists(dst):
            src_size = sum(os.path.getsize(os.path.join(src,f))
                for f in os.listdir(src) if os.path.isfile(os.path.join(src,f)))
            dst_size = sum(os.path.getsize(os.path.join(dst,f))
                for f in os.listdir(dst) if os.path.isfile(os.path.join(dst,f)))
            if src_size > dst_size:
                shutil.rmtree(dst); shutil.move(src, dst)
            else:
                shutil.rmtree(src)
        else:
            shutil.move(src, dst)
    # Clean empty
    if not [e for e in os.listdir(remove_path) if os.path.isdir(os.path.join(remove_path,e))]:
        shutil.rmtree(remove_path)

# 3D: Cross-author book moves (title under the wrong author)
book_moves = [
    ('03572', 'O Servo dos Ossos (105)', 'Anne Rice'),
    ('_', 'As Ultimas Quatro Coisas (612)', 'Paul Hoffman'),
    ('Carlos Heitor Cony', 'Viagem ao centro da terra (393)', 'Julio Verne'),
    # ...
]
for src_author, src_book, dest_author in book_moves:
    src_path = os.path.join(base, src_author, src_book)
    if not os.path.isdir(src_path): continue
    dest_path = os.path.join(base, dest_author, src_book)
    os.makedirs(os.path.join(base, dest_author), exist_ok=True)
    if not os.path.exists(dest_path):
        shutil.move(src_path, dest_path)
```

## Results of the real case

| Metric | Before | After |
|---------|:-----:|:------:|
| Author dirs | 362 | 302 |
| Total subdirectories | 1480 | 802 |
| Ghosts removed | 544 | 0 |
| Duplicates removed | 99 | 0 |
| Cross-author merges | 32 titles | resolved |
| Restored from trash | — | 78 books → 303 total |
