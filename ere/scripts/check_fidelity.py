#!/usr/bin/env python3
"""ERE — fidelity check.

Verifies that the facts frozen in pipeline step 1 (entities, numbers, dates,
literal quotes) still appear in the refined text.

Usage:
    check_fidelity.py <refined.txt> <frozen.json> [--json] [--ignore-case]
    check_fidelity.py --selftest

frozen.json accepts a grouped object or a flat list:

    {"entities": [...], "numbers": [...], "quotes": [...]}
    ["...", "..."]

Keys are labels. A key containing "quote", "cit" or "verbatim" is matched
case-sensitively — a quotation may not be re-capitalized or re-agreed to fit
the new sentence. Every other key is matched case-insensitively. Comparison
ignores whitespace runs and quote-style differences (curly/straight/guillemets).

Exit codes: 0 = all frozen items present, 1 = items missing, 2 = usage/IO error.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

_QUOTE_MARKERS = ("quote", "cit", "verbatim")


def _norm(text: str) -> str:
    """Collapse whitespace and unify quote glyphs before comparing."""
    text = text.replace("\u00a0", " ")
    for src, dst in (("\u201c", '"'), ("\u201d", '"'), ("\u2018", "'"),
                     ("\u2019", "'"), ("\u00ab", '"'), ("\u00bb", '"')):
        text = text.replace(src, dst)
    return re.sub(r"\s+", " ", text).strip()


def _case_sensitive(key: str) -> bool:
    lowered = key.lower()
    return any(marker in lowered for marker in _QUOTE_MARKERS)


def load_frozen(path: str) -> list:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        return [(str(key), [str(item) for item in value]) for key, value in data.items()]
    if isinstance(data, list):
        return [("facts", [str(item) for item in data])]
    raise ValueError("frozen.json must be an object of lists or a flat list")


def check(refined_text: str, groups: list, force_ignore_case: bool = False) -> list:
    haystack = _norm(refined_text)
    haystack_folded = haystack.casefold()
    results = []
    for key, items in groups:
        case_sensitive = _case_sensitive(key) and not force_ignore_case
        missing = []
        for item in items:
            needle = _norm(item)
            found = (needle in haystack) if case_sensitive else (needle.casefold() in haystack_folded)
            if not found:
                missing.append(item)
        results.append({
            "category": key,
            "total": len(items),
            "found": len(items) - len(missing),
            "case_sensitive": case_sensitive,
            "missing": missing,
        })
    return results


def _selftest() -> int:
    refined = ('Dijo: "nunca se habia registrado una perdida". Perdio USD 1.023 '
               'millones en 2025.')
    groups = [
        ("numbers", ["USD 1.023 millones", "2025", "el BCRA"]),
        ("quotes", ["nunca se habia registrado una perdida", "Nunca se habia"]),
    ]
    res = check(refined, groups)
    ok = (res[0]["found"] == 2 and res[0]["missing"] == ["el BCRA"]
          and res[1]["found"] == 1 and res[1]["missing"] == ["Nunca se habia"])
    # whitespace runs inside a quote must not defeat the match
    ok = ok and check("Libro: \u00abAgua  y  sal\u00bb", [("quotes", ["Agua y sal"])])[0]["found"] == 1
    print("selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main(argv: list) -> int:
    if "--selftest" in argv:
        return _selftest()

    positional = [arg for arg in argv[1:] if not arg.startswith("--")]
    if len(positional) != 2:
        print(__doc__.strip(), file=sys.stderr)
        return 2

    try:
        refined = Path(positional[0]).read_text(encoding="utf-8")
        groups = load_frozen(positional[1])
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    results = check(refined, groups, force_ignore_case="--ignore-case" in argv)
    total = sum(item["total"] for item in results)
    missing = sum(len(item["missing"]) for item in results)

    if "--json" in argv:
        print(json.dumps({"total": total, "missing": missing, "results": results},
                         ensure_ascii=False, indent=2))
    else:
        for item in results:
            state = "ok" if not item["missing"] else "MISSING"
            print(f"{item['category']:<12} {item['found']}/{item['total']}  {state}")
            for lost in item["missing"]:
                print(f"  - {lost}")
        print(f"\n{total - missing}/{total} frozen items preserved")

    return 0 if missing == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
