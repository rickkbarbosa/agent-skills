#!/usr/bin/env python3
"""
Calibre MCP — Standalone CLI

Multi-platform: works with or without Hermes Agent.
- Hermes: called via terminal() or execute_code()
- OpenClaw: called directly from CLI
- Anywhere: pure Python, only requires `requests`

Connects to the Calibre-Web MCP sidecar (SSE endpoint) and calls tools.

Usage:
  # Search books
  python3 scripts/calibre-mcp.py search "Asimov"

  # Get book details
  python3 scripts/calibre-mcp.py details 129

  # List shelves
  python3 scripts/calibre-mcp.py shelves

  # Audit: books missing cover/format/tags
  python3 scripts/calibre-mcp.py audit cover

  # Shelf operations
  python3 scripts/calibre-mcp.py create-shelf "Favoritos"
  python3 scripts/calibre-mcp.py shelf-contents 1
  python3 scripts/calibre-mcp.py add-to-shelf 1 129
  python3 scripts/calibre-mcp.py remove-from-shelf 1 129

  # Verbose / JSON
  python3 scripts/calibre-mcp.py search "Asimov" --json
  python3 scripts/calibre-mcp.py details 129 --verbose

  # Custom endpoint
  python3 scripts/calibre-mcp.py search "Asimov" --url http://192.168.1.100:8085

Auth mode (for the MCP sidecar — via env or .env file):
  CALIBRE_WEB_URL=http://calibre-web:8083
  CALIBRE_WEB_USER=admin
  CALIBRE_WEB_PASS=admin123
  MCP_SERVER_URL=http://calibre-mcp:8085
"""

import argparse
import json
import os
import sys
import urllib.request
import urllib.error

# ---------------------------------------------------------------------------
# - MCP Client (pure stdlib — no requests dependency)                       -
# ---------------------------------------------------------------------------

class MCPClient:
    """Minimal MCP client over HTTP (JSON-RPC via POST)."""

    def __init__(self, server_url: str):
        self.server_url = server_url.rstrip("/")

    def _rpc(self, method: str, params: dict | None = None):
        """Send a JSON-RPC request to the MCP server."""
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": method,
            "params": params or {},
        }
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url=f"{self.server_url}/rpc",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            return {"error": {"code": e.code, "message": body}}
        except urllib.error.URLError as e:
            return {"error": {"code": 0, "message": str(e.reason)}}

    def list_tools(self) -> list:
        """List all available MCP tools."""
        resp = self._rpc("tools/list")
        return resp.get("result", {}).get("tools", [])

    def call_tool(self, name: str, args: dict | None = None):
        """Call an MCP tool by name."""
        return self._rpc("tools/call", {"name": name, "arguments": args or {}})


# ---------------------------------------------------------------------------
# - CLI Interface                                                           -
# ---------------------------------------------------------------------------

def load_env():
    """Load .env file if present (next to script or cwd)."""
    for candidate in [
        os.path.join(os.path.dirname(__file__), "..", ".env"),
        os.path.join(os.getcwd(), ".env"),
    ]:
        candidate = os.path.abspath(candidate)
        if os.path.isfile(candidate):
            with open(candidate) as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, _, val = line.partition("=")
                    os.environ.setdefault(key.strip(), val.strip())
            break


def detect_server_url() -> str:
    """Detect MCP server URL from env or .env."""
    return os.environ.get(
        "MCP_SERVER_URL",
        os.environ.get("CALIBRE_WEB_URL", "http://calibre-mcp:8085"),
    )


def main():
    load_env()

    parser = argparse.ArgumentParser(
        description="Calibre MCP — Standalone CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--url", help="MCP server URL (overrides env)")
    parser.add_argument("--json", action="store_true", help="Output raw JSON")
    parser.add_argument(
        "--verbose", "-v", action="store_true", help="Show extra info"
    )

    sub = parser.add_subparsers(dest="command", required=True)

    # search
    p = sub.add_parser("search", help="Search books by title/author/tag")
    p.add_argument("query", help="Search query (prefix: author:, title:, tag:)")
    p.add_argument("--limit", type=int, default=10, help="Max results")

    # details
    p = sub.add_parser("details", help="Get book details")
    p.add_argument("book_id", type=int, help="Book ID")

    # shelves
    sub.add_parser("shelves", help="List all shelves")

    # shelf-contents
    p = sub.add_parser("shelf-contents", help="List books on a shelf")
    p.add_argument("shelf_id", type=int, help="Shelf ID")

    # create-shelf
    p = sub.add_parser("create-shelf", help="Create a new shelf")
    p.add_argument("name", help="Shelf name")
    p.add_argument("--public", action="store_true", help="Make public")

    # add-to-shelf
    p = sub.add_parser("add-to-shelf", help="Add book to shelf")
    p.add_argument("shelf_id", type=int)
    p.add_argument("book_id", type=int)

    # remove-from-shelf
    p = sub.add_parser("remove-from-shelf", help="Remove book from shelf")
    p.add_argument("shelf_id", type=int)
    p.add_argument("book_id", type=int)

    # delete-shelf
    p = sub.add_parser("delete-shelf", help="Delete a shelf")
    p.add_argument("shelf_id", type=int)

    # audit
    p = sub.add_parser("audit", help="Audit books missing a field")
    p.add_argument(
        "field",
        choices=["cover", "format", "tags"],
        default="cover",
        nargs="?",
        help="Field to check (default: cover)",
    )

    # tools
    sub.add_parser("tools", help="List available MCP tools")

    args = parser.parse_args()

    server_url = args.url or detect_server_url()
    client = MCPClient(server_url)

    # --- Command dispatch ---

    if args.command == "tools":
        tools = client.list_tools()
        if args.json:
            print(json.dumps(tools, indent=2, ensure_ascii=False))
        else:
            print(f"🔧 MCP Tools ({len(tools)}):")
            for t in tools:
                desc = t.get("description", "")
                print(f"  • {t['name']} — {desc}" if desc else f"  • {t['name']}")

    elif args.command == "search":
        result = client.call_tool("search_books", {"query": args.query, "limit": args.limit})
        books = result.get("result", {}).get("content", [])
        if not isinstance(books, list):
            books = [books] if books else []

        if args.json:
            print(json.dumps({"query": args.query, "books": books}, indent=2, ensure_ascii=False))
        else:
            if not books:
                print(f"📚 No books found for \"{args.query}\"")
                return
            print(f"📚 Books found for \"{args.query}\":")
            for b in books:
                text = b.get("text", "")
                # Parse the MCP text response which is formatted like:
                # ID: 129 - Title: Expressões Regulares - Author: Aurelio Marinho Jargas
                print(f"  📖 {text}")

    elif args.command == "details":
        result = client.call_tool("get_book_details", {"book_id": args.book_id})
        detail = result.get("result", {}).get("content", {})
        if isinstance(detail, list):
            # MCP often returns content as list of text/uri items
            parts = []
            for item in detail:
                if isinstance(item, dict):
                    parts.append(item.get("text", "") or json.dumps(item, ensure_ascii=False))
                else:
                    parts.append(str(item))
            detail_text = "\n".join(parts)
        else:
            detail_text = json.dumps(detail, indent=2, ensure_ascii=False)

        if args.json:
            print(json.dumps({"book_id": args.book_id, "details": detail}, indent=2, ensure_ascii=False))
        else:
            print(f"📖 Detalhes do livro ID {args.book_id}:")
            print(detail_text)

    elif args.command == "shelves":
        result = client.call_tool("list_shelves")
        shelves = result.get("result", {}).get("content", [])
        if not isinstance(shelves, list):
            shelves = [shelves] if shelves else []

        if args.json:
            print(json.dumps(shelves, indent=2, ensure_ascii=False))
        else:
            if not shelves:
                print("📂 Nenhuma prateleira encontrada")
                return
            print(f"📂 Prateleiras ({len(shelves)}):")
            for s in shelves:
                text = s.get("text", "") if isinstance(s, dict) else str(s)
                print(f"  📁 {text}")

    elif args.command == "shelf-contents":
        result = client.call_tool("get_shelf_contents", {"shelf_id": args.shelf_id})
        content = result.get("result", {}).get("content", [])
        if args.json:
            print(json.dumps({"shelf_id": args.shelf_id, "books": content}, indent=2, ensure_ascii=False))
        else:
            print(f"📂 Shelf contents ID {args.shelf_id}:")
            for item in content if isinstance(content, list) else [content]:
                text = item.get("text", "") if isinstance(item, dict) else str(item)
                print(f"  📖 {text}")

    elif args.command == "create-shelf":
        result = client.call_tool(
            "create_shelf",
            {"name": args.name, "public": args.public},
        )
        if args.json:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        else:
            print(f"✅ Prateleira \"{args.name}\" criada")

    elif args.command == "add-to-shelf":
        result = client.call_tool(
            "add_book_to_shelf",
            {"shelf_id": args.shelf_id, "book_id": args.book_id},
        )
        if args.json:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        else:
            print(f"✅ Livro {args.book_id} added to shelf {args.shelf_id}")

    elif args.command == "remove-from-shelf":
        result = client.call_tool(
            "remove_book_from_shelf",
            {"shelf_id": args.shelf_id, "book_id": args.book_id},
        )
        if args.json:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        else:
            print(f"✅ Livro {args.book_id} removido da prateleira {args.shelf_id}")

    elif args.command == "delete-shelf":
        result = client.call_tool("delete_shelf", {"shelf_id": args.shelf_id})
        if args.json:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        else:
            print(f"✅ Prateleira {args.shelf_id} deletada")

    elif args.command == "audit":
        result = client.call_tool("list_books_missing", {"field": args.field})
        books = result.get("result", {}).get("content", [])
        if args.json:
            print(json.dumps({"field": args.field, "books": books}, indent=2, ensure_ascii=False))
        else:
            print(f"🔍 Livros sem campo \"{args.field}\":")
            for b in books if isinstance(books, list) else [books]:
                text = b.get("text", "") if isinstance(b, dict) else str(b)
                print(f"  ⚠️  {text}")

    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
