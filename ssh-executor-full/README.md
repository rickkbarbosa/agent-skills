# ssh-executor-full

**v2.4.1 — Full** — Complete SSH remote command execution with sudo support, password auth, and environment-level dangerous-ops gate.

> ⚠️ **Production note:** When sudo and password auth are not required, prefer the base edition (`ssh-executor`). The full edition has a larger attack surface.

## What changed in 2.4.1

Security audit response — honest documentation and stale key cleanup:

- **Fixed "never touches disk" claim** — now accurately describes the ssh-agent + fallback-to-tmpfs model
- **New `ssh-keys.sh cleanup`** subcommand — list and shred stale temp keys from interrupted `kill -9` sessions
- **Safety docs updated** — credential hygiene section now references cleanup procedure

## Features

| Feature | Availability |
|---|---|
| Key-based auth (`--key`, `--vault-key`) | ✅ |
| Password auth (`--ssh-pass-*`) | ✅ |
| Sudo execution (`--sudo`) | ✅ |
| Sudo password (vault/env/prompt) | ✅ |
| `SSH_EXECUTOR_ALLOW_DANGEROUS` gate | ✅ |
| ControlMaster multiplexing | ✅ |
| Strict host-key checking | ✅ |
| JSON output | ✅ |
| Temp key cleanup (`ssh-keys.sh cleanup`) | ✅ |

## Included files

- `SKILL.md` — full skill documentation (with sudo/password sections)
- `scripts/ssh-run.sh` — dispatcher (full)
- `scripts/ssh-run-native.sh` — native SSH backend (481 lines, with sudo)
- `scripts/ssh-keys.sh` — key management (with cleanup subcommand)
- `scripts/ssh-client.py` — Paramiko backend (shared)
- `references/safety.md` — safety guidelines (full, with dangerous gate)
- `references/` — vault, troubleshooting, field guides
- `manifest.json` — skill metadata
- `release.json` — release info
- `LICENSE.md` — MIT
- `README.md` — this file

## Usage

```bash
# Key-based (same as base)
ssh-run.sh --host server --user admin --vault-key prod -- 'uptime'

# With sudo (requires env gate)
SSH_EXECUTOR_ALLOW_DANGEROUS=1 ssh-run.sh --host server --user admin \
    --sudo --sudo-pass-vault prod --confirm-dangerous -- 'systemctl restart nginx'

# Cleanup stale temp keys
ssh-keys.sh cleanup
ssh-keys.sh cleanup --force
```

## Public metadata

- **Slug:** `ssh-executor-full`
- **Version:** `2.4.1`
- **Display Name:** `SSH Executor (Full)`
- **Tags:** `ssh, remote, cross-platform, sudo, devops, multiplexing, security-hardened`

> Full SSH execution with sudo, password auth, vault integration, and environment-level dangerous-ops gate. Honest security documentation.
