# Searching an Author's Collection via Remote SSH + False Positive Filter

> Proven recipe for listing an author's collection on a remote server
> when there is no local access to the container (containers do not start on the
> instance, Calibre Web runs on another host).

## Full flow

```bash
# 1. Restore SSH key from the vault (vault-resolver directly)
echo '{"ids":["ssh-id-rsa"]}' | vault-resolver resolve 2>/dev/null | \
  python3 -c "import sys,json; print(json.load(sys.stdin)['values'].get('ssh-id-rsa',''))" \
  > /tmp/ssh-vault-key
chmod 600 /tmp/ssh-vault-key

# 2. List the author's books via calibredb in the remote container
ssh -F /dev/null -i /tmp/ssh-vault-key -o StrictHostKeyChecking=no \
  <user>@<IP> "docker exec calibre-web sh -c \
  \"calibredb list --library-path /books --search 'author:NOME AUTOR' --for-machine\""

# 3. Clean up the key after use
rm -f /tmp/ssh-vault-key
```

## ⚠️ CRITICAL: `--search 'author:X'` does FUZZY MATCHING

The `calibredb list --search 'author:Name'` **does not filter by exact author**. It
returns any author whose name contains/approximates the searched term. Real case
(session 2026-08): searching `author:Stephen King` returned **99 results**, of
which:

| Type | Qty | Example |
|:-----|:---:|:--------|
| Pure Stephen King | 96 | A Dança da Morte, It, O Iluminado |
| **False positive** | 3 | **Stephen Hawking** (A Brief History of Time), **Stephen Cole** (AWS guide), **Stephen King & Owen King** (collab) |

**Always filter in Python by the EXACT `authors` field** before reporting:

```python
import sys, json
data = json.load(sys.stdin)
puro  = [b for b in data if set(b['authors'].split(' & ')) == {'Stephen King'} or b['authors'] == 'Stephen King']
# As for how strict to be, decide case by case:
#  - solo author: b['authors'] == 'Stephen King'  (excludes collabs)
#  - author as a member: 'Stephen King' in b['authors'].split(' & ')  (includes collabs)
outros = [b for b in data if b not in puro]
```

**Typical likely false positives (shared name):** Stephen King / Stephen
Hawking / Stephen Cole; George Orwell / George R.R. Martin; Stephen Baxter etc.
Common proper names spread the collisions.

## Access decision

- **Local container up** → use the MCP tools (`search_books`) directly, without SSH.
- **Local container does not start** (not present in `docker ps -a`) → this SSH flow
  via `<user>@<IP> docker exec calibre-web calibredb`.

## Note

- `--for-machine` returns only `id`, `authors`, `title` (no tags/formats).
- For formats/covers of a specific book: `calibredb show_metadata <id> --library-path /books`.
