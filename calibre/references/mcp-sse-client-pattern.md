# MCP SSE Client Pattern (Python)

> MCP client over SSE to interact with calibre-mcp (or any SSE MCP server)
> without depending on the MCP tools loaded in Hermes.

## When to Use

- The MCP server is configured but the tools do not appear in the agent's toolset
- The agent has no MCP tools available (e.g. exec provider without MCP)
- You need fine control over timeouts and sessions

## Full Code

```python
import json, socket, time, re, threading, queue

BASE = "calibre-mcp"
PORT = 8085
results = queue.Queue()
stop_flag = threading.Event()

class MCPClient:
    """MCP client over SSE with chunked reading and event parsing."""
    
    def connect_sse(self):
        """Thread: connects to /sse, reads the chunked transfer, queues responses."""
        self.sid = None
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(30)  # long timeout — search_books takes 12s
        s.connect((BASE, PORT))
        
        s.sendall(
            f"GET /sse HTTP/1.1\r\nHost: {BASE}:{PORT}\r\n"
            f"Accept: text/event-stream\r\nConnection: keep-alive\r\n\r\n"
            .encode()
        )
        
        buf = b""
        in_headers = True
        
        while not stop_flag.is_set():
            try:
                c = s.recv(1)
                if not c: break
                buf += c
                
                if in_headers:
                    if b'\r\n\r\n' in buf or b'\n\n' in buf:
                        in_headers = False
                        buf = b""
                    continue
                
                # Chunked transfer reading
                if b'\r\n' in buf:
                    line, rest = buf.split(b'\r\n', 1)
                    try: chunk_size = int(line.strip(), 16)
                    except:
                        buf = rest
                        continue
                    buf = rest
                    
                    if chunk_size == 0:
                        buf = b""
                        continue
                    
                    while len(buf) < chunk_size + 2:
                        more = s.recv(chunk_size + 10)
                        if not more: break
                        buf += more
                    
                    text = buf[:chunk_size].decode(errors='replace')
                    buf = buf[chunk_size+2:]
                    
                    # Parse SSE events
                    cur_evt = ''
                    for line in text.split('\n'):
                        line = line.strip()
                        if line.startswith('event:'):
                            cur_evt = line[6:].strip()
                        elif line.startswith('data:'):
                            data = line[5:].strip()
                            if cur_evt == 'endpoint':
                                m = re.search(r'session_id=([a-f0-9]+)', data)
                                if m: self.sid = m.group(1)
                            elif cur_evt == 'message':
                                try:
                                    results.put(json.loads(data))
                                except json.JSONDecodeError:
                                    pass
                            cur_evt = ''
                            
            except socket.timeout:
                continue
            except (BrokenPipeError, ConnectionResetError):
                break
        
        s.close()
    
    def send(self, method, params=None, id=1):
        """POST a JSON-RPC message to the session messages endpoint."""
        body = json.dumps({
            "jsonrpc": "2.0", 
            "id": id, 
            "method": method, 
            "params": params or {}
        })
        
        ps = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        ps.settimeout(10)
        ps.connect((BASE, PORT))
        ps.sendall(
            f"POST /messages/?session_id={self.sid} HTTP/1.1\r\n"
            f"Host: {BASE}:{PORT}\r\n"
            f"Content-Type: application/json\r\n"
            f"Content-Length: {len(body)}\r\n"
            f"Connection: close\r\n\r\n"
            f"{body}".encode()
        )
        # Drain HTTP response (always "202 Accepted")
        while True:
            try:
                c = ps.recv(1)
                if not c: break
            except socket.timeout:
                break
        ps.close()


# ── USAGE ──

client = MCPClient()
t = threading.Thread(target=client.connect_sse, daemon=True)
t.start()
time.sleep(1)          # Wait for SSE handshake

# 1. Initialize
client.send("initialize", {
    "protocolVersion": "2025-11-19",
    "capabilities": {},
    "clientInfo": {"name": "hermes", "version": "1.0"}
}, id=1)
time.sleep(2)
# Drain init
while not results.empty(): results.get_nowait()

# 2. Search books (slow! ~8-12s)
client.send("tools/call", {
    "name": "search_books",
    "arguments": {"query": "a", "limit": 3}
}, id=2)
time.sleep(15)    # Wait for the slow response

# 3. Collect results
while not results.empty():
    r = results.get_nowait()
    is_err = r.get('result', {}).get('isError')
    content = r.get('result', {}).get('content', [])
    if content and not is_err:
        text = content[0].get('text', '')
        books = json.loads(text)
        for b in books:
            print(f"[{b['id']}] {b['title']} — {b.get('authors', '?')}")
    else:
        print(f"Error: {content[0]['text'] if content else r}")

stop_flag.set()
time.sleep(0.5)
```

## Tools Available in the MCP

| Tool | Description | Input |
|------|-------------|-------|
| `list_shelves` | Lists shelves | `{}` |
| `get_shelf_contents` | Books on a shelf | `{shelf_id: int}` |
| `search_books` | Full-text search in the library | `{query: str, limit?: int}` |
| `get_book_details` | Metadata for a book | `{book_id: int}` |
| `list_books_missing` | Books missing field X | `{field: str, search_query?: str, limit?: int}` |
| `create_shelf` | Creates a shelf | `{name: str, public?: bool}` |
| `delete_shelf` | Removes a shelf | `{shelf_id: int}` |
| `add_book_to_shelf` | Adds a book to the shelf | `{shelf_id: int, book_id: int}` |
| `remove_book_from_shelf` | Removes a book from the shelf | `{shelf_id: int, book_id: int}` |
| `set_shelf_public` | Toggles visibility | `{shelf_id: int, public: bool}` |

## Pitfalls

- **search_books is SLOW** (8–15s) — there is no cancellation support
- **get_book_details** returns error `302 FOUND` (redirect) if Calibre Web
  requires authentication — the MCP sidecar does not log in automatically
- **list_books_missing** can also fail silently without auth
- **list_shelves** returns an empty list if no shelf has been created
- **Each POST opens a new TCP connection** — there is no pool
- **Session IDs are ephemeral** — each GET /sse generates a new one. Use the same
  session_id in all POSTs for the same work session
- Calibre Web (`calibre-web:8083`) **is not reachable** from the Hermes container —
  all traffic goes through the MCP sidecar
