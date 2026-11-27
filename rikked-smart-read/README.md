# rikked-smart-read

> Cascading URL reader, cheapest path first — plus recovery when the page blocks you.

Reads the main content of a URL spending **zero credits in most cases**: try the free path first and
climb one rung per failure.

- **Skill name:** `rikked-smart-read`
- **Version:** `1.2.0`

## The ladder

| # | Route | Cost |
|---|-------|------|
| 1 | `defuddle parse <url> --md` | zero |
| 2 | `curl -sL <url>` → stdin → `defuddle parse - --md` | zero |
| 3 | `web_extract` (Firecrawl) | credits |
| 4 | blocked-page recovery: Wayback → archive.today → Jina → API-first → browser | zero to cheap |

Rung 4 exists because 403/429, WAF, paywall and bot walls are not extractor problems: the origin is
not serving the page. Instead of retrying the URL, the skill looks for a **copy** with provenance
preserved (`snapshot` cited with its date vs `live` cited normally).

## Contents

- `SKILL.md` — the full spec: ladder, failure heuristic, verification, pitfalls
- `references/blocked-page.md` — rung 4 in depth: manual routes, fake successes, proxy relays
- `scripts/recover_page.py` — runs the whole recovery ladder and validates every body (stdlib only)

## Install

```bash
git clone <this-repo> && cp -r rikked-smart-read ~/.hermes/skills/
```

Requires the `defuddle` CLI on `PATH` (`npm install -g defuddle`).

## Sanitization

Package is sanitized: absolute paths, hosts and credentials from the origin environment were replaced
with placeholders or portable paths (`~/.npm-global`, `~/.local/bin`). No secrets are distributed.
