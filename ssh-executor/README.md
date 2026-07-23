# ssh-executor

**v2.4.1 — Base (key-only)** — Lightweight SSH remote command execution with minimal attack surface.

## What changed in 2.4.1

Security audit response — honest documentation and stale key cleanup:

- **Fixed "never touches disk" claim** — now accurately describes the ssh-agent + fallback-to-tmpfs model
- **New `ssh-keys.sh cleanup`** subcommand — list and shred stale temp keys from interrupted `kill -9` sessions
- **Safety docs updated** — credential hygiene section now references cleanup procedure
- All changes are documentation + tooling only; no behavioral changes to execution paths

## Features

- **Key-based auth only** — no password, no sudo, no `sshpass`
- **Vault integration** — SSH keys stored in Vaultwarden, loaded via ssh-agent
- **Honest security model** — keys stay in memory with ssh-agent; tmpfs fallback documented
- **ControlMaster multiplexing** — 1 TCP connection, reused across multiple commands
- **Strict host-key checking** — no blind `StrictHostKeyChecking=no`
- **JSON output** — structured, parseable results
- **Safety guardrails** — dangerous commands require `--confirm-dangerous`
- **Temp key cleanup** — `ssh-keys.sh cleanup` lists and shreds stale key files

## Included files

- `SKILL.md` — full skill documentation
- `scripts/ssh-run.sh` — dispatcher
- `scripts/ssh-run-native.sh` — native SSH backend (key-only)
- `scripts/ssh-keys.sh` — key management (with cleanup subcommand)
- `scripts/ssh-client.py` — Paramiko backend (shared)
- `references/safety.md` — safety guidelines (base)
- `references/` — vault integration, troubleshooting, and field guides
- `manifest.json` — skill metadata
- `release.json` — release info
- `LICENSE.md` — MIT
- `README.md` — this file

## Public metadata

- **Slug:** `ssh-executor`
- **Version:** `2.4.1`
- **Tags:** `ssh, remote, cross-platform, devops, multiplexing, security-hardened`

> Key-only SSH execution with vault-backed keys, ControlMaster multiplexing, strict host-key verification, and honest security documentation. Zero sudo, zero password auth.
