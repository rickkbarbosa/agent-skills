#!/usr/bin/env python3
"""
Calibre CLI — Portable Standalone Client

Multi-platform: works on Hermes (via terminal/execute_code), OpenClaw,
or any Linux/macOS system. Zero Hermes dependencies. Only requires Python 3
stdlib (urllib + xml.etree for OPDS).

Connects directly to Calibre-Web (not the MCP sidecar), so the MCP sidecar
is NOT required — just a running Calibre-Web instance.

Usage:
  # Search books (via OPDS)
  python3 scripts/calibre-cli.py search "Asimov"
  python3 scripts/calibre-cli.py search "author:Aurelio" --json

  # Get book details
  python3 scripts/calibre-cli.py details 129
  python3 scripts/calibre-cli.py details 129 --verbose

  # List shelves
  python3 scripts/calibre-cli.py shelves

  # Get shelf contents
  python3 scripts/calibre-cli.py shelf-contents 1

  # Export book content (extract text via calibredb)
  python3 scripts/calibre-cli.py export 129

  # Audit: books missing metadata
  python3 scripts/calibre-cli.py audit cover    # books without cover
  python3 scripts/calibre-cli.py audit format   # books without format
  python3 scripts/calibre-cli.py audit tags     # books without tags

Auth (.env file, env vars, or --user/--pass):
  CALIBRE_WEB_URL=http://calibre-web:8083
  CALIBRE_WEB_USER=admin
  CALIBRE_WEB_PASS=<password>
"""

import argparse
import base64
import json
import os
import re
import sys
import urllib.request
import urllib.error
import urllib.parse
import xml.etree.ElementTree as ET

# ---------------------------------------------------------------------------
# - OPDS / Calibre-Web Client (pure stdlib)                                 -
# ---------------------------------------------------------------------------

class CalibreClient:
    """Client for Calibre-Web OPDS and HTML APIs."""

    def __init__(self, base_url: str, username: str, password: str):
        self.base_url = base_url.rstrip("/")
        self.auth_header = self._make_auth(username, password)

    @staticmethod
    def _make_auth(user: str, password: str) -> str:
        """Basic Auth header value."""
        raw = f"{user}:{password}".encode("utf-8")
        return f"Basic {base64.b64encode(raw).decode('ascii')}"

    def _request(self, url: str, accept: str = "application/atom+xml") -> tuple[int, str]:
        """Make an HTTP GET request."""
        req = urllib.request.Request(
            url,
            headers={
                "Authorization": self.auth_header,
                "Accept": accept,
                "User-Agent": "calibre-cli/1.0",
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.status, resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            return e.code, body
        except urllib.error.URLError as e:
            return 0, str(e.reason)

    def _post(self, url: str, data: str = "", content_type: str = "application/x-www-form-urlencoded") -> tuple[int, str]:
        """Make an HTTP POST request (for shelf management)."""
        req = urllib.request.Request(
            url,
            data=data.encode("utf-8"),
            headers={
                "Authorization": self.auth_header,
                "Content-Type": content_type,
                "User-Agent": "calibre-cli/1.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.status, resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            return e.code, body
        except urllib.error.URLError as e:
            return 0, str(e.reason)

    # --- Search via OPDS ---

    def search(self, query: str, limit: int = 10) -> list[dict]:
        """Search books via OPDS catalog."""
        # OPDS search: /opds/search?query=<q>
        url = f"{self.base_url}/opds/search"
        params = urllib.parse.urlencode({"query": query})
        status, body = self._request(f"{url}?{params}")
        if status != 200:
            return [{"error": f"HTTP {status}: {body[:200]}"}]

        return self._parse_opds_feed(body, limit)

    def _parse_opds_feed(self, xml_body: str, limit: int) -> list[dict]:
        """Parse OPDS Atom feed into book entries."""
        books = []
        try:
            root = ET.fromstring(xml_body)
            ns = {
                "atom": "http://www.w3.org/2005/Atom",
                "opds": "http://opds-spec.org/2010/catalog",
                "dc": "http://purl.org/dc/terms/",
            }

            for entry in root.findall("atom:entry", ns):
                if len(books) >= limit:
                    break

                title = entry.findtext("atom:title", "", ns)
                author = ""
                author_el = entry.find("atom:author/atom:name", ns)
                if author_el is not None:
                    author = author_el.text or ""

                # Extract ID from the acquisition link or entry ID
                book_id = ""
                id_el = entry.find("atom:id", ns)
                if id_el is not None and id_el.text:
                    # ID format: urn:uuid:<book_id> or calibre:book:<id>
                    id_match = re.search(r'(\d+)$', id_el.text.strip())
                    if id_match:
                        book_id = id_match.group(1)

                # Try acquisition links for formats
                formats = []
                for link in entry.findall("atom:link", ns):
                    rel = link.get("rel", "")
                    href = link.get("href", "")
                    type_ = link.get("type", "")
                    if rel == "http://opds-spec.org/acquisition":
                        ext = self._format_from_type(type_)
                        if ext:
                            formats.append(ext)

                books.append({
                    "id": book_id,
                    "title": title,
                    "author": author,
                    "formats": ", ".join(formats) if formats else "unknown",
                })
        except ET.ParseError as e:
            return [{"error": f"XML parse error: {e}"}]

        return books

    @staticmethod
    def _format_from_type(mime: str) -> str:
        mapping = {
            "application/epub+zip": "epub",
            "application/pdf": "pdf",
            "application/x-mobipocket-ebook": "mobi",
            "application/vnd.amazon.ebook": "azw3",
            "text/html": "html",
            "text/plain": "txt",
        }
        return mapping.get(mime, mime)

    # --- Book details via OPDS ---

    def get_details(self, book_id: int) -> dict:
        """Get full metadata for a book via Calibre-Web OPDS."""
        # OPDS entry for a specific book
        url = f"{self.base_url}/opds/book/{book_id}"
        status, body = self._request(url)
        if status != 200:
            return {"error": f"HTTP {status}: {body[:300]}"}

        try:
            root = ET.fromstring(body)
            ns = {"atom": "http://www.w3.org/2005/Atom", "dc": "http://purl.org/dc/terms/"}

            title = root.findtext("atom:title", "", ns)
            author = ""
            author_el = root.find("atom:author/atom:name", ns)
            if author_el is not None:
                author = author_el.text or ""

            publisher = root.findtext("dc:publisher", "", ns)
            language = root.findtext("dc:language", "", ns)
            description = root.findtext("atom:summary", "", ns)

            results = {
                "id": str(book_id),
                "title": title,
                "author": author,
                "publisher": publisher,
                "language": language,
                "description": description[:500] if description else "",
                "format": "",
            }

            for link in root.findall("atom:link", ns):
                rel = link.get("rel", "")
                type_ = link.get("type", "")
                if rel == "http://opds-spec.org/acquisition":
                    ext = self._format_from_type(type_)
                    if ext:
                        results["format"] = ext
                        break

            return results
        except ET.ParseError as e:
            return {"error": f"XML parse error: {e}"}

    # --- Export (requires calibredb inside container) ---

    @staticmethod
    def export_book(book_id: int) -> None:
        """Print the calibredb export command (user runs on docker host)."""
        print(f"docker exec calibre-web calibredb export {book_id} \\")
        print(f"  --to-dir /tmp/book_export \\")
        print(f"  --single-sheet \\")
        print(f"  --asciiize")
        print()
        print(f"Then read: docker exec calibre-web cat /tmp/book_export/{book_id}/*.html")

    # --- Shelf management ---

    def list_shelves(self) -> list[dict]:
        """List shelves via Calibre-Web OPDS."""
        url = f"{self.base_url}/opds/shelf/all"
        status, body = self._request(url)
        if status != 200:
            return [{"error": f"HTTP {status}"}]

        shelves = []
        try:
            root = ET.fromstring(body)
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            # Get the feed title to confirm
            feed_title = root.findtext("atom:title", "", ns)
            for entry in root.findall("atom:entry", ns):
                title = entry.findtext("atom:title", "", ns)
                # Extract shelf ID from the href
                href = ""
                link = entry.find("atom:link", ns)
                if link is not None:
                    href = link.get("href", "")

                shelf_id = ""
                id_match = re.search(r'shelf/(\d+)', href)
                if id_match:
                    shelf_id = id_match.group(1)

                shelves.append({
                    "id": shelf_id,
                    "name": title,
                    "href": href,
                })
        except ET.ParseError as e:
            return [{"error": f"XML: {e}"}]

        return shelves

    def get_shelf_contents(self, shelf_id: int, limit: int = 20) -> list[dict]:
        """Get books on a shelf."""
        url = f"{self.base_url}/opds/shelf/{shelf_id}"
        status, body = self._request(url)
        if status != 200:
            return [{"error": f"HTTP {status}"}]

        return self._parse_opds_feed(body, limit)

    def create_shelf(self, name: str, public: bool = False) -> dict:
        """Create a new shelf via Calibre-Web HTML API."""
        data = urllib.parse.urlencode({
            "name": name,
            "is_public": "on" if public else "",
        })
        status, body = self._post(f"{self.base_url}/shelf/add", data)
        return {"status": status, "name": name}

    def add_to_shelf(self, shelf_id: int, book_id: int) -> dict:
        """Add a book to a shelf."""
        # See if we can via POST
        import http.client
        # Use raw request with cookies needed for HTML API
        try:
            data = urllib.parse.urlencode({
                "shelf_id": shelf_id,
                "book_id": book_id,
            }).encode("utf-8")
            req = urllib.request.Request(
                f"{self.base_url}/ajax/shelf/add_book",
                data=data,
                headers={
                    "Authorization": self.auth_header,
                    "Content-Type": "application/x-www-form-urlencoded",
                    "X-Requested-With": "XMLHttpRequest",
                    "User-Agent": "calibre-cli/1.0",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                return {"status": resp.status, "book_id": book_id, "shelf_id": shelf_id}
        except urllib.error.HTTPError as e:
            return {"error": f"HTTP {e.code}", "hint": "May need session cookie auth (MCP or calibredb)"}

    # --- Audit ---

    @staticmethod
    def audit(field: str) -> None:
        """Print instructions for auditing missing fields via calibredb."""
        print(f"📋 To find books missing '{field}', run on the docker host:")
        print()
        if field == "cover":
            print("  calibredb list --for-machine | python3 -c \"")
            print("    import json, sys")
            print('    books = json.load(sys.stdin)')
            print('    for b in books:')
            print('        if not b.get("cover"):')
            print('            print(f"  {b[\'id\']}: {b.get(\'title\',\'?\')}")')
            print('  \"')
        elif field == "format":
            print("  calibredb list --for-machine | python3 -c \"")
            print("    import json, sys")
            print('    books = json.load(sys.stdin)')
            print('    for b in books:')
            print('        if not b.get("formats"):')
            print('            print(f"  {b[\'id\']}: {b.get(\'title\',\'?\')}")')
            print('  \"')
        elif field == "tags":
            print("  calibredb list --for-machine | python3 -c \"")
            print("    import json, sys")
            print('    books = json.load(sys.stdin)')
            print('    for b in books:')
            print('        if not b.get("tags"):')
            print('            print(f"  {b[\'id\']}: {b.get(\'title\',\'?\')}")')
            print('  \"')

    # --- mcporter integration (if available) ---

    @staticmethod
    def mcporter_call(tool: str, **kwargs) -> str:
        """Generate mcporter call command for OpenClaw users with mcporter CLI.
        
        This is printed as a suggestion — the user runs it directly in their
        OpenClaw environment if mcporter is installed.
        """
        args = " ".join(f"{k}={v}" for k, v in kwargs.items())
        return f"mcporter call calibre-web.{tool} {args}"


# ---------------------------------------------------------------------------
# - CLI Interface                                                           -
# ---------------------------------------------------------------------------

def load_env():
    """Load .env file if present."""
    cwd = os.getcwd()
    search_paths = [
        os.path.join(os.path.dirname(__file__), "..", ".env"),
        os.path.join(cwd, ".env"),
        os.path.join(cwd, "calibre.env"),
    ]
    for candidate in search_paths:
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


def get_credentials(args) -> tuple[str, str, str]:
    """Resolve credentials: CLI flags > env vars > defaults."""
    url = args.url or os.environ.get("CALIBRE_WEB_URL", "http://calibre-web:8083")
    user = getattr(args, "user", None) or os.environ.get("CALIBRE_WEB_USER", "admin")
    pwd = getattr(args, "password", None) or os.environ.get("CALIBRE_WEB_PASS", "<password>")
    return url, user, pwd


def print_books_table(books: list[dict]):
    """Pretty print book list."""
    print(f"{'ID':>5} {'Title':<50} {'Author':<30} {'Format':<10}")
    print("-" * 100)
    for b in books:
        if "error" in b:
            print(f"  ⚠️  {b['error']}")
            continue
        print(f"{b.get('id', '?'):>5} {b.get('title', '?')[:48]:<50} {b.get('author', '')[:28]:<30} {b.get('formats', '')[:8]:<10}")


def main():
    load_env()

    parser = argparse.ArgumentParser(
        description="Calibre CLI — Portable Standalone Client",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--url", help="Calibre-Web URL (overrides env)")
    parser.add_argument("--user", help="Calibre-Web username (overrides env)")
    parser.add_argument("--password", help="Calibre-Web password (overrides env)")
    parser.add_argument("--json", action="store_true", help="Output raw JSON")
    parser.add_argument("--verbose", "-v", action="store_true", help="Show extra info")

    sub = parser.add_subparsers(dest="command", required=True)

    # search
    p = sub.add_parser("search", help="Search books by title/author/tag")
    p.add_argument("query", help="Search query (supports author:, title:)")
    p.add_argument("--limit", type=int, default=10, help="Max results")

    # details
    p = sub.add_parser("details", help="Get book metadata")
    p.add_argument("book_id", type=int, help="Book ID")

    # shelves
    sub.add_parser("shelves", help="List all shelves")

    # shelf-contents
    p = sub.add_parser("shelf-contents", help="Books on a shelf")
    p.add_argument("shelf_id", type=int)

    # create-shelf
    p = sub.add_parser("create-shelf", help="Create shelf (HTML API)")
    p.add_argument("name", help="Shelf name")
    p.add_argument("--public", action="store_true")

    # add-to-shelf
    p = sub.add_parser("add-to-shelf", help="Add book to shelf (may need MCP)")
    p.add_argument("shelf_id", type=int)
    p.add_argument("book_id", type=int)

    # export
    p = sub.add_parser("export", help="Show export command for reading a book")
    p.add_argument("book_id", type=int)

    # audit
    p = sub.add_parser("audit", help="Show audit instructions for books")
    p.add_argument("field", choices=["cover", "format", "tags"], default="cover", nargs="?")

    # mcporter
    p = sub.add_parser("mcporter", help="Show mcporter command equivalents")
    p.add_argument("mcp_tool", nargs="?", help="MCP tool name (search_books, get_book_details, etc.)")
    p.add_argument("params", nargs="*", help="key=value parameters")

    args = parser.parse_args()
    url, user, pwd = get_credentials(args)
    client = CalibreClient(url, user, pwd)

    # --- Dispatch ---

    if args.command == "search":
        books = client.search(args.query, args.limit)
        if args.json:
            print(json.dumps(books, indent=2, ensure_ascii=False))
        elif books and "error" in books[0]:
            print(f"⚠️  Search error: {books[0]['error']}")
        elif not books:
            print(f"📚 No books found for \"{args.query}\"")
        else:
            print(f"📚 Search: \"{args.query}\" ({len(books)} results)")
            print_books_table(books)

    elif args.command == "details":
        detail = client.get_details(args.book_id)
        if args.json:
            print(json.dumps(detail, indent=2, ensure_ascii=False))
        elif "error" in detail:
            print(f"⚠️  {detail['error']}")
        else:
            print(f"📖 Book ID {detail['id']}")
            print(f"   Title:     {detail.get('title', '?')}")
            print(f"   Author:      {detail.get('author', '?')}")
            print(f"   Publisher:    {detail.get('publisher', '?')}")
            print(f"   Language:     {detail.get('language', '?')}")
            print(f"   Format:    {detail.get('format', '?')}")
            if detail.get("description"):
                desc = detail["description"]
                if len(desc) > 300:
                    desc = desc[:300] + "..."
                print(f"   Description:  {desc}")

    elif args.command == "shelves":
        shelves = client.list_shelves()
        if args.json:
            print(json.dumps(shelves, indent=2, ensure_ascii=False))
        elif not shelves:
            print("📂 No shelves found")
        else:
            print(f"📂 Shelves ({len(shelves)}):")
            for s in shelves:
                name = s.get("name", "?")
                sid = s.get("id", "?")
                print(f"   📁 [{sid}] {name}")

    elif args.command == "shelf-contents":
        books = client.get_shelf_contents(args.shelf_id)
        if args.json:
            print(json.dumps(books, indent=2, ensure_ascii=False))
        elif not books:
            print(f"📂 Shelf {args.shelf_id} empty")
        else:
            print(f"📂 Shelf contents {args.shelf_id}:")
            print_books_table(books)

    elif args.command == "create-shelf":
        result = client.create_shelf(args.name, args.public)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"✅ Shelf \"{args.name}\" created (HTTP status {result['status']})")

    elif args.command == "add-to-shelf":
        result = client.add_to_shelf(args.shelf_id, args.book_id)
        if args.json:
            print(json.dumps(result, indent=2))
        elif "error" in result:
            print(f"⚠️  {result['error']}")
            print(f"💡 Tip: use mcporter (if available):")
            print(f"   {client.mcporter_call('add_book_to_shelf', shelf_id=args.shelf_id, book_id=args.book_id)}")
            print(f"💡 Or use calibredb (inside the container):")
            print(f"   docker exec calibre-web calibredb add /books/...  # not for shelf management")
        else:
            print(f"✅ Book {args.book_id} added to shelf {args.shelf_id}")

    elif args.command == "export":
        client.export_book(args.book_id)

    elif args.command == "audit":
        client.audit(args.field)

    elif args.command == "mcporter":
        if args.mcp_tool:
            params = {}
            for p in args.params:
                if "=" in p:
                    k, v = p.split("=", 1)
                    params[k] = v
            print(client.mcporter_call(args.mcp_tool, **params))
        else:
            print("Available MCP tools via mcporter:")
            print()
            for tool in [
                "search_books query=\"Asimov\"",
                "get_book_details book_id=129",
                "list_shelves",
                "get_shelf_contents shelf_id=1",
                "list_books_missing field=cover",
                "create_shelf name=Favoritos",
                "add_book_to_shelf shelf_id=1 book_id=129",
                "remove_book_from_shelf shelf_id=1 book_id=129",
                "set_shelf_public shelf_id=1 public=true",
                "delete_shelf shelf_id=1",
            ]:
                print(f"   mcporter call calibre-web.{tool}")


if __name__ == "__main__":
    main()
