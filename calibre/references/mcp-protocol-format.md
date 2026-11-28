# MCP Protocol — Call Format

> The tools are already loaded by the Hermes Agent. You do **NOT** need
> to connect to SSE manually, do a handshake or assemble JSON-RPC.
> This reference is only for debugging or direct use via `terminal`.

## Call via Hermes (recommended)

```yaml
# The tools are already available as native Hermes tools.
# Just call them by name with the correct arguments.
# Ex: search_books(query="Asimov", limit=5)
```

## Direct call via terminal (debugging)

If you need to test manually, the protocol over SSE is:

### 1. Connect to SSE

```bash
curl -N http://calibre-mcp:8085/sse
```

Returns:
```
event: endpoint
data: /messages/?session_id=<id>
```

### 2. Initialize

POST to the received endpoint:

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "initialize",
  "params": {
    "protocolVersion": "2025-11-25",
    "capabilities": {},
    "clientInfo": {"name": "hermes", "version": "1.0"}
  }
}
```

### 3. Call the tool

```json
{
  "jsonrpc": "2.0",
  "id": 2,
  "method": "tools/call",
  "params": {
    "name": "search_books",
    "arguments": {
      "query": "author:Asimov",
      "limit": 5
    }
  }
}
```

> ⚠️ **Important:** The method is `tools/call`, not the tool name.
> The tool name goes in `params.name`.
> The arguments go in `params.arguments`.

### 4. Response

It arrives through the SSE stream as `event: message` with `data: {jsonrpc...}`.

## All available tools

| Name | Call | Description |
|------|---------|-----------|
| `search_books` | `search_books(query="texto", limit=10)` | Searches books |
| `get_book_details` | `get_book_details(book_id=357)` | Book details |
| `list_shelves` | `list_shelves()` | Lists shelves |
| `get_shelf_contents` | `get_shelf_contents(shelf_id=1)` | Shelf contents |
| `list_books_missing` | `list_books_missing(field="cover")` | Audit |
| `create_shelf` | `create_shelf(name="Favoritos")` | Creates a shelf |
| `delete_shelf` | `delete_shelf(shelf_id=1)` | Removes a shelf |
| `add_book_to_shelf` | `add_book_to_shelf(shelf_id=1, book_id=357)` | Adds a book |
| `remove_book_from_shelf` | `remove_book_from_shelf(shelf_id=1, book_id=357)` | Removes a book |
| `set_shelf_public` | `set_shelf_public(shelf_id=1, public=true)` | Visibility |
