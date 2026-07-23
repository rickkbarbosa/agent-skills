# ssh-executor

**v2.4.0 — Base (key-only)** — Lightweight SSH remote command execution with minimal attack surface.

## What changed in 2.4.0

The skill was split into two editions:

| | **ssh-executor** (base) | **ssh-executor-full** |
|---|---|---|
| Auth | Key only (`--key`, `--vault-key`) | Key + password (`--ssh-pass-*`) |
| Sudo | ❌ Not available | ✅ vault / env / prompt |
| `sshpass` dependency | ❌ | ✅ (optional) |
| Dangerous gate (`SSH_EXECUTOR_ALLOW_DANGEROUS`) | ❌ | ✅ |
| Code size | 270 lines (native) | 481 lines (native) |
| Audit surface | Minimal | Complete |

## Features

- **Key-based auth only** — no password, no sudo, no `sshpass`
- **Vault integration** — SSH keys stored in Vaultwarden, loaded via ssh-agent
- **ControlMaster multiplexing** — 1 TCP connection, reused across multiple commands
- **Strict host-key checking** — no blind `StrictHostKeyChecking=no`
- **JSON output** — structured, parseable results
- **Safety guardrails** — dangerous commands require `--confirm-dangerous`

## Included files

- `SKILL.md` — full skill documentation
- `scripts/ssh-run.sh` — dispatcher
- `scripts/ssh-run-native.sh` — native SSH backend (key-only)
- `scripts/ssh-keys.sh` — key management
- `scripts/ssh-client.py` — Paramiko backend (shared)
- `references/safety.md` — safety guidelines (base)
- `references/` — vault integration, troubleshooting, and field guides
- `manifest.json` — skill metadata
- `release.json` — release info
- `LICENSE.md` — MIT
- `README.md` — this file

## Public metadata

- **Slug:** `ssh-executor`
- **Version:** `2.4.0`
- **Tags:** `ssh, remote, cross-platform, devops, multiplexing, security-hardened`

> Key-only SSH execution with vault-backed keys, ControlMaster multiplexing, and strict host-key verification. Zero sudo, zero password auth.
