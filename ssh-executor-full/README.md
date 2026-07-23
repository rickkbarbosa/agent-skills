# ssh-executor-full

**v2.4.0 — Full** — Complete SSH remote command execution with sudo support, password auth, and environment-level dangerous-ops gate.

> ⚠️ **Production note:** When sudo and password auth are not required, prefer the base edition (`ssh-executor`). The full edition has a larger attack surface.

## What is ssh-executor-full?

This is the **complete** edition of ssh-executor, including:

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

## Included files

- `SKILL.md` — full skill documentation (with sudo/password sections)
- `scripts/ssh-run.sh` — dispatcher (full)
- `scripts/ssh-run-native.sh` — native SSH backend (481 lines, with sudo)
- `scripts/ssh-keys.sh` — key management (shared)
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
```

## Public metadata

- **Slug:** `ssh-executor-full`
- **Version:** `2.4.0`
- **Display Name:** `SSH Executor (Full)`
- **Tags:** `ssh, remote, cross-platform, sudo, devops, multiplexing, security-hardened`

> Full SSH execution with sudo, password auth, vault integration, and environment-level dangerous-ops gate.
