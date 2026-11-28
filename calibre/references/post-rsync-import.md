# Post-Rsync Import — Full Lifecycle

> Complete sequence to import a Calibre library after an `rsync`
> from another server, removing ghosts, importing new books, cleaning
> disk duplicates and restoring whatever is in `.caltrash`.

## Cycle Overview

```
rsync source/ destination/
     │
     ▼
1. Remove ghosts (folders without files)
     │
     ▼
2. Identify new books (not in the DB)
     │
     ▼
3. Import in batch — use sequential add WITHOUT stopping the container
     │
     ▼
4. Remove post-import ghosts (10-15% of the additions)
     │
     ▼
5. Identify duplicates on disk (folder IDs × DB IDs)
     │
     ▼
6. Remove duplicates (frees ~75% of the space)
     │
     ▼
7. Verificar estado final
```

## 🔌 Remote Access via SSH

When Calibre Web runs on a remote server, run the commands via SSH.

### 1. Resolve the SSH Key from the Vault

```bash
# Restore SSH key from Vaultwarden to a temporary file
ssh-keys.sh restore id-rsa
# → /tmp/ssh-vault-XXXXXXX (temp file path)

# ALWAYS clean up after use
rm -f /tmp/ssh-vault-*
```

`ssh-keys.sh` is part of the `ssh-executor` skill (`<skills-dir>/ssh-executor/scripts/ssh-keys.sh`).

### 2. Connect and Run Commands

```bash
# Single command
ssh -i /tmp/ssh-vault-XXXXXXX -o StrictHostKeyChecking=accept-new \
  <user>@<IP> "docker exec calibre-web <comando>"

# Interactive session (multiple commands)
ssh -i /tmp/ssh-vault-XXXXXXX <user>@<IP>
```

### 3. Run Scripts on the Remote Server

For long scripts (importing hundreds of books):

```bash
# 1. Copy script to the server
scp -i /tmp/ssh-vault-XXXXXXX /tmp/script.py \
  <user>@<IP>:/tmp/meu_script.py

# 2. Copy into the container (if it needs to run inside the container)
ssh -i /tmp/ssh-vault-XXXXXXX <user>@<IP> \
  "docker cp /tmp/meu_script.py calibre-web:/tmp/meu_script.py"

# 3. Run in the background with nohup
ssh -i /tmp/ssh-vault-XXXXXXX <user>@<IP> \
  "nohup python3 /tmp/meu_script.py > /tmp/output.log 2>&1 & echo PID:$!"

# 4. Monitor progress
ssh -i /tmp/ssh-vault-XXXXXXX <user>@<IP> \
  "cat /tmp/output.log"

# 5. Check whether the process is still running
ssh -i /tmp/ssh-vault-XXXXXXX <user>@<IP> \
  "ps aux | grep meu_script | grep -v grep"
```

### 4. Quick SQLite via SSH

```bash
ssh -i /tmp/ssh-vault-XXXXXXX <user>@<IP> \
  "docker exec calibre-web sqlite3 /books/metadata.db 'SELECT COUNT(*) FROM books'"
```

### 5. ⚠️ SSH Pitfalls

- **Temporary key**: `ssh-keys.sh restore` creates a file at `/tmp/ssh-vault-*` that **is not cleaned automatically**. Always run `rm -f /tmp/ssh-vault-*` when done.
- **Character escaping**: Nested shell (local → SSH → container → sh) requires extra care with quotes and special characters. Prefer Python scripts copied to the remote server.
- **Long timeout**: Commands that take minutes (e.g. batch `calibredb add`) need an adequate timeout. Commands that take 10+ min should run via `nohup` in the background.

## Step 1: Remove Ghosts

Before any import, clean directories without real files:

```bash
find /books -mindepth 2 -maxdepth 2 -type d | while read d; do
  files=$(ls "$d/" | grep -vcE '^(cover\.jpg|metadata\.opf|\.)$')
  [ "$files" -eq 0 ] && echo "$d"
done | xargs rm -rf
```

Or, more efficiently, via Python:

```python
import os, subprocess

base = '/books'
r = subprocess.run(['find', base, '-mindepth', '2', '-maxdepth', '2', '-type', 'd'],
                   capture_output=True, text=True)
for d in r.stdout.strip().split('\n'):
    if not d: continue
    files = [f for f in os.listdir(d) if os.path.isfile(os.path.join(d, f))]
    real = [f for f in files if f.lower() not in ('cover.jpg', 'metadata.opf', 'metadata.opf.orig')]
    if not real:
        subprocess.run(['rm', '-rf', d])
```

## Step 2: Identify New Books

### Method 2: By ID (recommended via SSH/remote)

When the filesystem is not accessible locally, compare the numeric IDs
extracted from the folder names with the DB IDs:

```python
import subprocess, re

# DB IDs
r = subprocess.run(
    ["docker", "exec", "calibre-web", "sqlite3", "/books/metadata.db",
     "SELECT id FROM books"],
    capture_output=True, text=True
)
db_ids = set(r.stdout.strip().split())

# Folders on disk with IDs in the name (format: "Title (ID)")
r2 = subprocess.run(
    ["docker", "exec", "calibre-web", "find", "/books", "-maxdepth", "3",
     "-type", "d", "-name", "*(*)"],
    capture_output=True, text=True
)

novos_paths = []
for p in r2.stdout.strip().split("\n"):
    if not p.strip(): continue
    m = re.search(r"\((\d+)\)$", p)
    if m and m.group(1) not in db_ids:
        novos_paths.append(p)

print(f"New folders: {len(new_paths)}")
```

**Advantage of the ID method**: faster (no need to read OPFs), works
remotely with a single `find` call, and identifies exactly which folders
`calibredb add` will process.

## Step 3: Batch Import

### Correct Approach — Sequential add WITHOUT stopping the container

Contrary to what was thought, `calibredb add` **works with the container running**
when called sequentially (one book at a time instead of one giant batch).
In real tests with 495 books, 0 failures with the container active.

**Proven workflow (495 imports, 0 failures):**

```python
import subprocess, time, re

# Collect new folders (see Step 2, Method 2)
# ...

for i, folder in enumerate(new_paths, 1):
    # Check whether the folder contains a book file
    r = subprocess.run(
        ["docker", "exec", "calibre-web", "find", folder, "-type", "f"],
        capture_output=True, text=True, timeout=10
    )
    files = [f for f in r.stdout.strip().split("\n") if f.strip()]
    arquivos_livro = [f for f in arquivos
                      if not re.search(r"\.(opf|jpg|jpeg|png|gif|db)$", f, re.I)]
    if not arquivos_livro:
        continue  # skips empty folders

    r2 = subprocess.run(
        ["docker", "exec", "calibre-web", "calibredb", "add", folder,
         "--library-path", "/books"],
        capture_output=True, text=True, timeout=60
    )
    if r2.returncode == 0:
        sucesso += 1

    time.sleep(0.5)  # light rate limit
```

**Performance**: ~0.6s per book, 495 books in ~5 minutes. **Real result**: 495/495 OK, 0 failures with the container running.

### ⚠️ Post-import check: compare DB vs disk by ID

After the import, `calibredb add` creates NEW standardized folders
(format `Author/Book (NEW_ID)/`) and the old folders with the original
IDs remain on disk. This means that:

- **The DB does not grow proportionally** to the number of imported folders
- **Old folders become orphans** (their IDs are not in the DB)
- The real wasted space can be ~35% of the disk

**Always check parity** after a batch import using the ID
comparison method (Step 5 below), not by the number of imported
folders.

## Step 4: Remove Post-Import Ghosts

Batch `calibredb add` **creates 10-15% format-less entries** (ghosts) —
DB entries that appear in the list but have no file in the `data` table.
Always check and clean after the import:

```bash
# 1. Check for ghosts
docker exec calibre-web sqlite3 /books/metadata.db \
  "SELECT COUNT(*) FROM books b WHERE NOT EXISTS (SELECT 1 FROM data d WHERE d.book=b.id);"

# 2. Collect IDs and remove
GHOSTS=$(docker exec calibre-web sqlite3 /books/metadata.db \
  "SELECT GROUP_CONCAT(id,',') FROM books b WHERE NOT EXISTS (SELECT 1 FROM data d WHERE d.book=b.id);")

if [ -n "$GHOSTS" ]; then
  docker stop calibre-web && sleep 2
  docker start calibre-web && sleep 3
  docker exec calibre-web calibredb remove --library /books/ $GHOSTS
  docker restart calibre-web
fi
```

## Step 5: Identify Disk Duplicates (by ID)

### `calibredb add` CREATES new folders — the old ones become orphans

This is the most critical point of the post-import workflow. `calibredb add`
**does not use** the existing folder — it creates a NEW standardized FOLDER
(in the format `Author/Book (NEW_ID)/`) and COPIES the book file there.

**Consequence**: after importing 495 folders, the DB has 822 books, but the disk
has 1.405 folders — the 495 old ones + the 126 new ones created by `calibredb add`
+ the duplicates that already existed. In the real case, 495 of the 1.405 folders were
orphans (the ID is not in the DB).

### Correct Method: Comparison by ID

The best approach is to compare IDs — not titles. Each book folder in Calibre
has the format `Title (ID)` with the numeric ID at the end. Compare DB IDs
vs folder IDs on disk:

```python
import subprocess, re, os

# DB IDs
r = subprocess.run(["sqlite3", "/books/metadata.db", "SELECT id FROM books"],
                   capture_output=True, text=True)
db_ids = set(r.stdout.strip().split())

# Folders on disk with IDs
r2 = subprocess.run(["find", "/books", "-maxdepth", "3", "-type", "d"],
                    capture_output=True, text=True)

# Group folders by ID
folders_by_id = {}
for p in r2.stdout.strip().split("\n"):
    if not p.strip() or "/.trash/" in p:
        continue
    m = re.search(r"\((\d+)\)$", p)
    if m:
        pid = m.group(1)
        if pid not in folders_by_id:
            folders_by_id[pid] = []
        folders_by_id[pid].append(p)

# IDs that exist in folders but not in the DB = orphans
orphans = set(folders_by_id.keys()) - db_ids
print(f"Orphan IDs: {len(orfas)}")

# Move to trash
os.makedirs("/books/.trash", exist_ok=True)
for pid in sorted(orfas):
    for folder in folders_by_id[pid]:
        subprocess.run(["mv", folder, "/books/.trash/"])
```

## Step 6: Remove Disk Duplicates

After confirming the books are in the DB, remove the duplicate folders:

```bash
# Removes the trash for good
rm -rf /books/.trash
```

## Step 7: Final Verification

```bash
docker exec calibre-web sqlite3 /books/metadata.db '
  SELECT "TOTAL", COUNT(*) FROM books;
  SELECT "COM_CAPA", COUNT(*) FROM books WHERE has_cover=1;
  SELECT "GHOSTS", COUNT(*) FROM books b WHERE NOT EXISTS (SELECT 1 FROM data d WHERE d.book=b.id);
  SELECT "AUTORES", COUNT(DISTINCT author_sort) FROM books;
'
```

### Disk x DB parity check

```python
import subprocess, re

r1 = subprocess.run(
    ["docker", "exec", "calibre-web", "sqlite3", "/books/metadata.db",
     "SELECT id FROM books"],
    capture_output=True, text=True)
db_ids = set(r1.stdout.strip().split())

r2 = subprocess.run(
    ["docker", "exec", "calibre-web", "find", "/books", "-maxdepth", "3",
     "-type", "d"], capture_output=True, text=True)

disk_ids = set()
for p in r2.stdout.strip().split("\n"):
    m = re.search(r"\((\d+)\)$", p)
    if m and "/.trash/" not in p:
        disk_ids.add(m.group(1))

print(f"DB: {len(db_ids)} | Disco: {len(disk_ids)}")
print(f"Match: {len(disk_ids & db_ids)}/{len(db_ids)}")
print(f"Orphans (on disk, not in DB): {len(disk_ids - db_ids)}")
print(f"Fantasmas (DB sem disco): {len(db_ids - disk_ids)}")
```

## Reference Metrics (real case)

| Phase | DB | Dirs | Ghosts | Size |
|:-----|:--:|:----:|:------:|:-------:|
| Post-sync | 303 | 927 | 74 | 3.3G |
| After ghost removal | 303 | 927 | 0 | 3.3G |
| After 1st import (312 books) | 615 | 1401 | 115 | 3.8G |
| After removing ghosts | 696 | 1401 | 0 | 3.8G |
| After 2nd import (112 books) | 803 | 1713 | 107 | 4.0G |
| After final ghost removal | 696 | 1713 | 0 | 4.0G |
| After cleanup by ID | 822 | 907 | 0 | ~2.7T |
| **After removing trash** | **822** | **907** | **0** | **~2.6T** |

## Short Checklist (SSH + Remote)

```bash
# 0. Prepare SSH key
ssh-keys.sh restore id-rsa
KEY=$(ls /tmp/ssh-vault-*)

# 1. Scan — how many new folders?
ssh -i $KEY <user>@<IP> "docker exec calibre-web sh -c '
  sqlite3 /books/metadata.db \"SELECT id FROM books\" > /tmp/db_ids.txt
  find /books -maxdepth 3 -type d -name \"*(*)\" | grep -oP \"\(\\\\d+\)\$\" | tr -d \"()\" | sort -u > /tmp/disk_ids.txt
  echo \"DB: \$(wc -l < /tmp/db_ids.txt) | Disco: \$(wc -l < /tmp/disk_ids.txt)\"
'"

# 2. Import (via copied script)
scp -i $KEY import.py <user>@<IP>:/tmp/
ssh -i $KEY <user>@<IP> "nohup python3 /tmp/import.py > /tmp/import.log 2>&1 &"

# 3. Clean up orphans (via copied script)
scp -i $KEY cleanup.py <user>@<IP>:/tmp/
ssh -i $KEY <user>@<IP> "docker cp /tmp/cleanup.py calibre-web:/tmp/"
ssh -i $KEY <user>@<IP> "docker exec calibre-web python3 /tmp/cleanup.py"

# 4. Verify
ssh -i $KEY <user>@<IP> "docker exec calibre-web sqlite3 /books/metadata.db \"SELECT COUNT(*) FROM books\""

# 5. Clean up key
rm -f /tmp/ssh-vault-*
```
