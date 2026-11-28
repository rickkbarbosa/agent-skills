# Docker API Exec Pattern for Calibre

> How to run `calibredb` commands via the Docker unix socket without the `docker` CLI.

## Problem

The Hermes container may not have the `docker` CLI installed, but the socket
`/var/run/docker.sock` is mounted. We need to run `calibredb` in the
container `calibre-web`.

## Solution: curl + Docker Exec API

### Full flow (2 steps)

```
POST /containers/{container}/exec    → creates the exec session (returns exec_id)
POST /exec/{exec_id}/start           → starts it and captures the output
```

### Python helper (Tty=false — multiplexed output)

```python
import subprocess, json, struct

SOCKET = "/var/run/docker.sock"
CONTAINER = "calibre-web"

def dex(cmd):
    """Executa comando no container, retorna stdout."""
    body = json.dumps({"Cmd": cmd, "AttachStdout": True, "AttachStderr": True})
    r = subprocess.run(["curl", "-s", "--unix-socket", SOCKET, "-X", "POST",
        f"http://localhost/containers/{CONTAINER}/exec",
        "-H", "Content-Type: application/json", "-d", body],
        capture_output=True, text=True, timeout=15)
    exec_id = json.loads(r.stdout)["Id"]
    
    r2 = subprocess.run(["curl", "-s", "--unix-socket", SOCKET, "-X", "POST",
        f"http://localhost/exec/{exec_id}/start",
        "-H", "Content-Type: application/json",
        "-d", '{"Detach": false, "Tty": false}'],
        capture_output=True, timeout=30)
    
    raw = r2.stdout
    # Format: [type(1)][pad(3)][len(4)][data]
    # type: 1=stdout, 2=stderr
    out = []
    i = 0
    while i < len(raw):
        if i + 8 > len(raw): break
        mlen = struct.unpack('>I', raw[i+4:i+8])[0]
        if i + 8 + mlen > len(raw): break
        if raw[i] in (1, 2):
            out.append(raw[i+8:i+8+mlen].decode(errors='replace'))
        i += 8 + mlen
    return ''.join(out)

# Usage
result = dex(["calibredb", "list", "--with-library", "/books", "--limit", "5"])
```

### Bash helper (Tty=true — plain output)

```bash
docker_exec() {
    local container="$1" cmd="$2"
    local exec_id=$(curl -s --unix-socket /var/run/docker.sock -X POST \
        "http://localhost/containers/$container/exec" \
        -H "Content-Type: application/json" \
        -d "{\"Cmd\": [\"sh\", \"-c\", $(echo "$cmd" | python3 -c "import sys,json;print(json.dumps(sys.stdin.read().strip()))")], \"AttachStdout\": true, \"AttachStderr\": true}" \
        | python3 -c "import sys,json;print(json.load(sys.stdin)['Id'])")
    curl -s --unix-socket /var/run/docker.sock -X POST \
        "http://localhost/exec/$exec_id/start" \
        -H "Content-Type: application/json" \
        -d '{"Detach": false, "Tty": true}'
}

# Usage
docker_exec "calibre-web" "calibredb list --with-library /books --limit 5"
```

## ⚠️ Pitfalls

### 1. `--with-library` is TWO arguments

```python
# ❌ WRONG
["calibredb", "list", "--with-library /books"]
# → calibredb: error: no such option: --with-library /books

# ✅ CORRECT
["calibredb", "list", "--with-library", "/books"]
```

### 2. Multiplex stream offset

The `start` with `Tty: false` returns data in the format:
```
[type:1B][pad:3B][length:4B big-endian][data:length B]
```

**Position of the length:** bytes 4-7 (NOT bytes 1-4). Use `struct.unpack('>I', raw[i+4:i+8])`.

### 3. `Tty: true` without multiplex

With `Tty: true`, the output is plain text (no stream headers). Simpler
to parse, but with no stdout/stderr separation.

### 4. `sh -c` for complex commands

For pipes, redirects, or commands with quotes, use `["sh", "-c", "comando completo"]`
instead of an argument array. Example:

```python
dex(["sh", "-c", "calibredb search --with-library /books 'Stephen King' | head -5"])
```

### 5. Running as user `abc`

The container uses `abc:abc`. Commands that create files (e.g. cover downloads)
need `chown abc:abc` afterwards, or run via `su - abc -c '...'`.

## Calibre-Web Credentials

In the `calibre-mcp` container:
- `CALIBRE_WEB_USER=admin`
- `CALIBRE_WEB_PASS=<password>`
- `CALIBRE_WEB_URL=http://calibre-web:8083`
