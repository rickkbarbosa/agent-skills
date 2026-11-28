# Background Exec Lifecycle via Docker API

> How to run long scripts in the background in the Calibre container and
> monitor progress without blocking the Hermes agent.

## Problem

Maintenance scripts (metadata enrichment, cover download in
batch) can take minutes. The standard `docker_sh()` is synchronous — it blocks
the agent until the command finishes, which is the timeout.

## Solution: Detached Exec + Log File Polling

Flow:
```
1. Create the exec with Detach=true → the script writes its output to a file
2. Poll periodically: check Running status via exec/json
3. When Running=false, read the log file
```

### Script inside the container vs script on the host

**ALWAYS copy the Python script into the container** (`/tmp/`) and
run `python3 /tmp/meu_script.py` — do not run Python on the host that
tries to call `calibredb` via remote subprocess. This isolates dependencies
and avoids path problems.

Copy the script into the container:
```bash
tar cvf - -C scripts bulk-covers-by-isbn.py \
  | curl -s --unix-socket /var/run/docker.sock --max-time 10 -X PUT \
    "http://localhost/containers/calibre-web/archive?path=/tmp/" \
    -H "Content-Type: application/x-tar" --data-binary @-
```

### 1. Start the script in the background

```python
import subprocess, json

# Creates the exec (does not start it yet)
body = json.dumps({"Cmd": ["sh", "-c",
    "python3 /tmp/meu_script.py > /tmp/job.log 2>&1; echo ===DONE=== >> /tmp/job.log"],
    "AttachStdout": False, "AttachStderr": False})
r = subprocess.run(["curl", "-s", "--unix-socket", "/var/run/docker.sock",
    "-X", "POST", "http://localhost/containers/calibre-web/exec",
    "-H", "Content-Type: application/json", "-d", body],
    capture_output=True, text=True, timeout=15)
exec_id = json.loads(r.stdout)["Id"]

# Starts it detached (does not wait for output)
subprocess.run(["curl", "-s", "--unix-socket", "/var/run/docker.sock",
    "-X", "POST", f"http://localhost/exec/{exec_id}/start",
    "-H", "Content-Type: application/json",
    "-d", '{"Detach": true}'],
    capture_output=True, timeout=10)
```

### 2. Check whether the job finished

```python
# Check whether the exec is still running
r = subprocess.run(["curl", "-s", "--unix-socket", "/var/run/docker.sock",
    "--max-time", "10", "-X", "GET",
    f"http://localhost/exec/{exec_id}/json"],
    capture_output=True, timeout=15)
data = json.loads(r.stdout)
running = data.get("Running", False)
# If Running=False, ExitCode will be available
```

Alternative: check the processes in the container:

```python
r = subprocess.run(["curl", "-s", "--unix-socket", "/var/run/docker.sock",
    "--max-time", "10", "-X", "GET",
    "http://localhost/containers/calibre-web/top?ps_args=ax"],
    capture_output=True, timeout=15)
data = json.loads(r.stdout)
procs = [p for p in data.get('Processes', [])
         if 'python3' in ' '.join(p[7:]) and 'cps.py' not in ' '.join(p[7:])]
# len(procs) == 0 → job finished
```

### 3. Read the result

After confirming that the job finished, read the log file:

```python
# Via exec/start (more reliable)
body = json.dumps({"Cmd": ["cat", "/tmp/job.log"],
    "AttachStdout": True, "AttachStderr": True})
r = subprocess.run(["curl", "-s", "--unix-socket", "/var/run/docker.sock",
    "-X", "POST", "http://localhost/containers/calibre-web/exec",
    "-H", "Content-Type: application/json", "-d", body],
    capture_output=True, text=True, timeout=15)
exec_id = json.loads(r.stdout)["Id"]
r2 = subprocess.run(["curl", "-s", "--unix-socket", "/var/run/docker.sock",
    "-X", "POST", f"http://localhost/exec/{exec_id}/start",
    "-H", "Content-Type: application/json",
    "-d", '{"Detach": false, "Tty": false}'],
    capture_output=True, timeout=30)

# Parse multiplexed output
raw = r2.stdout
out = b''
i = 0
while i + 8 <= len(raw):
    flen = int.from_bytes(raw[i+4:i+8], 'big')
    out += raw[i+8:i+8+flen]
    i += 8 + flen
log_content = out.decode('utf-8', errors='replace')
```

### 4. Alternative: Docker Archive API (GET archive)

```bash
curl -s --unix-socket /var/run/docker.sock --max-time 60 -X GET \
  "http://localhost/containers/calibre-web/archive?path=/tmp/job.log" \
  | tar xf - -O 2>/dev/null | tail -10
```

⚠️ The archive API can be slow (30-60s) when the container is under
network load. In that case, prefer `exec/start` with `cat`.

### 5. Copy the log to a mounted volume (extreme workaround)

When the archive and exec/start are slow (>30s), copy the log to
inside the mounted volume `/books/` (host bind mount) and read it from the
local filesystem:

```bash
# Inside the container:
cp /tmp/job.log /books/__job_log.txt

# On the host (if the mount is accessible):
cat <library-root>/__job_log.txt
```

Remember to clean up afterwards: `rm -f /books/__job_log.txt`

## The ===DONE=== Pattern

Include `echo ===DONE=== >> /tmp/job.log` after the main script in the
`sh -c` command. That way you can check whether the script finished
completely (not just whether the exec closed) by checking the last
line of the log.

```bash
tail -1 /tmp/job.log | grep -q 'DONE' && echo "Job completo"
```

## Docker API Timeout Patterns

The Docker API (via unix socket) can become UNRESPONSIVE when the
container is doing intensive network operations (e.g. 4 workers
downloading covers simultaneously):

- `POST /exec` — timeout when creating a new exec session
- `GET /archive` — timeout when packaging the file
- `GET /top` — timeout when listing processes

**Solution:** wait for the container to stabilize (~30s after the last network
process ends) before trying to read results. First check
whether there are processes running via `GET /containers/{id}/json` (lighter than
`top`).

```bash
# Lighter polling — container status only
curl -s --unix-socket /var/run/docker.sock --max-time 5 \
  http://localhost/containers/calibre-web/json \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['State']['Status'])"
# → "running" (does not indicate internal processes, but shows whether the daemon responds)
```

## Reference scripts

- `scripts/bulk-isbn-covers.py` — ISBN + covers in batch
- `scripts/bulk-covers-by-isbn.py` — covers by ISBN (fixed version)
- `scripts/bulk-metadata-v3.py` — metadata via HTTP API
