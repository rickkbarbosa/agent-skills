# Perfil de Validador Solana — Firedancer/Agave

Caso real: `m-ter-fogoval-tyo2-02` (64.130.44.167, TeraSwitch Tokyo) — Fogo Validator, rank #4 da rede Solana. Identificado 2026-08-10.

## Identificação rápida
- Binários em `/usr/local/bin/`: `fdctl` (Firedancer, ~1.2GB), `agave-validator`, `agave-watchtower`, `agave-ledger-tool`, `solana`, `solana-keygen`, `solana-mc` (Mission Control)
- Serviços systemd: `solana.service` (fdctl run / run-agave), `solana-mc.service`
- User de serviço dedicado (ex: `fogo` UID 997, home `/var/lib/fogo`), dados em `/var/lib/<user>/data` e `accountsnaps`
- Hostname sugere o operador: `m-ter-fogoval-tyo2-02` = Fogo Validator, TeraSwitch Tokyo (tyo2)
- Ubuntu 24.04, kernel 6.8, uptime de meses, load alto (20+) é baseline do Firedancer (316 tasks, 30+GB RAM)

## Portas típicas
| Porta | Processo |
|-------|----------|
| 8899/8900 | fdctl RPC (localhost) |
| 8081 | solana-mc (Mission Control) |
| 8000/7999 | gui/metric Firedancer |
| 9100 | node_exporter |
| 9115 | blackbox_exporter |
| 2020 | fluent-bit |
| 4330/44321-44323 | PCP suite (pmcd/pmproxy/pmlogger) |

## UFW típico (Solana)
- `10000:12000/tcp+udp` Anywhere — gossip/QUIC (necessário)
- `8001/udp`, `9010/udp` Anywhere
- `80/443` Anywhere
- `8080:8085` para peers/RPC consumers (AWS EC2: us-east-2, eu-west-1) + `10.0.0.0/8`
- `8000:8999` para IPs internos do mesmo provedor
- SSH `22` restrito ao bastion

## Queries RPC de saúde (localhost:8899)
```bash
curl -s http://127.0.0.1:8899 -X POST -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"getHealth"}'
# getSlot, getIdentity, getVoteAccounts
```
- `getVoteAccounts`: current[0] com `activatedStake` (÷1e9 = SOL), `commission`, `lastVote`, `rootSlot`, `delinquent`
- `getIdentity` → identidade do validador

## Achados comuns
- 🟡 Load alto (20+) — baseline do Firedancer, não é problema isolado
- 🟡 Portas Anywhere 10000:12000 — necessárias para rede Solana
- 🟡 Swap em uso (2-4G de 8G) — monitorar peak
- ℹ️ sSMTP "Unable to locate mail" — MTA não configurado, baixa prioridade
- ✅ SSH só via bastion, fail2ban ativo, sem senhas em CLI de processos

## Validação pública
- Buscar vote account pubkey na web (`"<vote_pubkey>" site:docs.fogo.io`) para confirmar identidade/rank
