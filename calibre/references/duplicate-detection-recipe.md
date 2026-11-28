# Duplicate Detection Recipe (Calibre)

> How to identify and remove duplicates in the Calibre library via the Docker API.

## Method: calibredb list + Python aggregate

### 1. Collect the full collection

```python
import subprocess, json, re
from collections import defaultdict

def docker_sh(container, cmd_str):
    body = json.dumps({"Cmd": ["sh", "-c", cmd_str],
                        "AttachStdout": True, "AttachStderr": True})
    r = subprocess.run(["curl", "-s", "--unix-socket", "/var/run/docker.sock",
        "-X", "POST", f"http://localhost/containers/{container}/exec",
        "-H", "Content-Type: application/json", "-d", body],
        capture_output=True, text=True, timeout=30)
    r2 = subprocess.run(["curl", "-s", "--unix-socket", "/var/run/docker.sock",
        "-X", "POST", f"http://localhost/exec/{json.loads(r.stdout)['Id']}/start",
        "-H", "Content-Type: application/json",
        "-d", '{"Detach": false, "Tty": true}'],
        capture_output=True, timeout=60)
    return r2.stdout.decode(errors='replace')

# ⚠️ Use --with-library (NOT --library-path, which is invalid)
raw = docker_sh("calibre-web",
    "calibredb list --with-library /books --for-machine 2>&1")
all_books = json.loads(raw)
```

### 2. Normalize and group

```python
def clean_title(t):
    t = t.lower().strip()
    t = re.sub(r'[^\w\s]', '', t)       # remove punctuation
    t = re.sub(r'\s+', ' ', t).strip()  # normalize spaces
    t = re.sub(r'^microsoft word .*? - ', '', t)  # strip import prefix
    return t

groups = defaultdict(list)
for b in all_books:
    groups[clean_title(b.get('title', ''))].append(b)
```

### 3. Decide which to keep (scoring)

Criterion: **most complete author** → **most formats**

```python
dupe_decisions = []
for title, books in sorted(groups.items()):
    if len(books) < 2: continue
    
    scored = []
    for b in books:
        score = 0
        author_str = str(b.get('authors', ''))
        if 'organiza' not in author_str.lower(): score += 1
        if b.get('authors') and len(author_str) > 3: score += 1
        score += len(b.get('formats', []))
        scored.append((score, b))
    
    scored.sort(key=lambda x: -x[0])
    keep = scored[0][1]
    remove_ids = [b['id'] for b in books if b['id'] != keep['id']]
    dupe_decisions.append({
        'title': books[0].get('title'),
        'count': len(books),
        'keep_id': keep['id'],
        'remove_ids': remove_ids,
    })
```

### 4. Remove duplicates

```python
all_to_remove = [i for d in dupe_decisions for i in d['remove_ids']]
ids_str = ' '.join(map(str, all_to_remove))
docker_sh("calibre-web",
    f"calibredb remove --with-library /books {ids_str}")
```

## Ghost Detection — Books with a cover but no file

A common form of duplicate is the **ghost**: a record that has `has_cover=1`
(appears in the library with a cover) but **no file format** in the
`data` table. These are leftovers from earlier imports where the real file went to
another ID.

**How to detect:**

```sql
-- Books with a cover but no file
SELECT b.id, b.title, b.has_cover
FROM books b
WHERE b.has_cover = 1
AND b.id NOT IN (SELECT DISTINCT book FROM data);
```

**Real cases (Jul 2026):** 4 Asimov duplicates (Caça aos Robôs, Fundação,
O Homem Bicentenário, O Cair da Noite) — the lower ID of each pair had a cover
but zero formats in `data`, while the higher ID had the real PDF.
All removed via `calibredb remove`.

- **872 books** total
- **60 duplicated titles** (all ×2 except 1 ×3)
- **61 books to remove** (first batch)
- Criterion used: author looks real > most complete author > most formats
- Common duplicates: punctuation variations in the author (Tolkien, García Márquez),
  typo in the name (Stepehn King), author vs included translator, numeric ID (03572)
- **4 Asimov ghosts** (2nd batch): IDs 354, 360, 367, 374 — they had a cover but
  **zero formats** in the `data` table. The pair (355, 361, 368, 375) had the real PDF.
  Removed via `calibredb remove`.
- **1 total junk** (3rd batch): ID 421 — title "Unknown", author "Unknown", path
  "Unknown/Unknown (421)". Removed.
- **Total removed**: 66 books (872 → **806**)

### Lessons learned

- Always check `has_cover=1 + sem formato = fantasma` after the initial dedup
- Pairs where one of the titles has `(organização)` in the author are always duplicates
  — the one with `(organização)` is the disposable one
- Remove the lower ID of the pair (assuming the higher one was imported later)
- `calibredb remove` works even with Calibre-Web running (warning only)

## ⚠️ CRITICAL — False Positive with Series (Do Not Do This)

### The problem: an aggressive normalizer collapses series

A title normalizer that strips **punctuation, subtitles and suffixes** will
group different volumes of the same series as "duplicates". Real example:

| Original title | Normalized (AGGRESSIVE) | Is it the same book? |
|:----------------|:------------------------|:-----------------|
| Torre Negra Vol 1 - O Pistoleiro | `torre negra vol` | ❌ Different volumes |
| Torre Negra Vol 2 - A Escolha dos Tres | `torre negra vol` | ❌ Different volumes |
| Torre Negra Vol 3 - As Terras Devastadas | `torre negra vol` | ❌ Different volumes |
| Crônicas Saxônicas: A Canção da Espada | `cronicas saxonicas` | ❌ Different books |
| Crônicas Saxônicas: O Último Reino | `cronicas saxonicas` | ❌ Different books |
| O Capital - Volume 1 | `o capital` | ❌ Different volumes |
| O Capital - Volume 2 | `o capital` | ❌ Different volumes |

**Real consequence:** 181 books removed, ~16 were from different series
that had been collapsed as "duplicates". The trash was deleted (`rm -rf` at
the end of the script), making recovery impossible.

### ✅ Safety rules for automatic dedup

1. **NEVER trust title normalization alone** — a title that varies
   by volume number, subtitle after `:` or a suffix in parentheses is
   **probably a different book**, not a duplicate.

2. **Compare original titles before grouping** — if the raw titles
   differ by more than case/accents/light punctuation, do NOT group:
   ```python
   def is_same_book(t1, t2):
       """Return True only if the difference is cosmetic."""
       t1n = re.sub(r'[^\w\s]', '', t1.lower()).strip()
       t2n = re.sub(r'[^\w\s]', '', t2.lower()).strip()
       t1n = re.sub(r'\s+', ' ', t1n)
       t2n = re.sub(r'\s+', ' ', t2n)
       # If after normalization they still differ by +20% in length, do NOT group
       if abs(len(t1n) - len(t2n)) / max(len(t1n), len(t2n)) > 0.2:
           return False
       # If one starts with the other's text but has a suffix (vol 2, etc), do NOT group
       if t2n.startswith(t1n) and len(t2n) > len(t1n) + 3:
           return False
       return t1n == t2n
   ```

3. **Always move to trash, NEVER delete in the same script**:
   ```python
   # ✅ RIGHT: move to .trash, do NOT delete in the same script
   TRASH = "/books/.trash_dedup_$(date +%s)"
   os.makedirs(TRASH, exist_ok=True)
   for folder in folders_to_remove:
       shutil.move(folder, TRASH)
   
   # ⛔ NEVER do this at the end of the script:
   # shutil.rmtree(TRASH)  ← PREVENTS RECOVERY
   
   # ✅ Instead, warn the user:
   print(f"Folders moved to {TRASH}")
   print(f"Check before deleting: ls -la {TRASH}")
   ```

4. **Minimum scoring to decide which to keep** — evaluate multiple criteria:
   ```python
   def score(livro_id):
       s = 0
       if tem_isbn(livro_id):  s += 2
       if tem_capa(livro_id):  s += 2
       s += count_tags(livro_id)
       if tem_sinopse(livro_id): s += 1
       return s
   ```
   And even then, only remove if the score difference is small (≤ 2 points)
   or if one of the items has zero formats (ghost).

5. **Always show the decisions for review** before executing removal:
   ```python
   print("REVIEW: removing the following:")
   for g in groups:
       print(f"  Keeping ID={g['keep']} | Removing IDs={g['remove']}")
   
   # Ask for confirmation
   resposta = input("Confirmar? (s/N): ")
   if resposta.lower() != 's':
       print("Abortado.")
       sys.exit(0)
   ```
   In remote scripts (no stdin), write a decision file and ask for
   asynchronous confirmation.

### 🔄 Recovery after a disastrous dedup

If the trash was deleted and books were lost:

| Method | Works? | Notes |
|:-------|:---------:|:------|
| `.caltrash` (calibredb remove without --permanent) | ✅ | The default `remove` moves to `.caltrash/b/`. Check with `ls /books/.caltrash/b/` |
| `restore_database` | ⚠️ Partial | Only if the OPFs are still in the folders (deleted folders = no OPF) |
| Re-sync from the source server | ✅ | If there is a backup/secondary server with the files |
| Hermes backup | ❌ | Agent backup, not library backup |
| `calibredb add` of the original files | ✅ | If the .epub/.mobi files exist elsewhere |

### ⚠️ The `rm -rf` at the end of the script is a trap

Dedup scripts that end with `rm -rf /books/.trash_dedup` eliminate
any chance of recovery. **Hard rule:** every batch removal script
must leave the trash intact at the end and explicitly warn the human.
