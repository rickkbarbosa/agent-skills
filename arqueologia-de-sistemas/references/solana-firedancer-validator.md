# Perfil: Validador Solana Firedancer (Fogo / TeraSwitch)

Perfil observado em 2026-08-10 na arqueologia de `m-ter-fogoval-tyo2-02` (64.130.44.167),
bare metal TeraSwitch Networks (AS20326), Tóquio JP. Host novo na infra — nada em
Latitude.sh, Strapi/Operations Panel, Zabbix ou SSH config antes da análise.

## Identificação rápida

- Hostname padrão do provedor: `m-ter-<validador>-<regiao>-<nn>` (fogoval = Fogo Validator, tyo2 = Tokyo)
- Naming interno: user de serviço `fogo` (UID 997, home `/var/lib/fogo`), shell /bin/bash
- Binários em `/usr/local/bin`: `fdctl` (~1.2GB), `agave-validator`, `agave-watchtower`,
  `agave-ledger-tool`, `solana`, `solana-keygen`, `solana-mc`
- Identidade/vote account visíveis via RPC local (getIdentity/getVoteAccounts) — validar
  publicamente no docs/provedor (ex: docs.fogo.io, rank #4 da rede)

## Processos esperados

- `fdctl run --config /var/lib/fogo/config/config.toml` + `fdctl run-agave` — Firedancer
  (service `solana.service`, roda como root e faz drop para user fogo; 316+ tasks, 30+ GiB RAM)
- `solana-mc` — Mission Control (service `solana-mc.service`, ~90 MiB)
- `solana block-production --output json` — monitor de produção de blocos
- `node_exporter`, `blackbox_exporter`, `fluent-bit`, `amazon-ssm-agent`, `fail2ban`,
  `strongswan-starter` (IPsec tunnels), PCP suite (pmcd/pmproxy/pmlogger), `auditd`

## Portas típicas

| Porta | Processo | Nota |
|-------|----------|------|
| 8899/8900 | fdctl RPC | escuta SÓ em 127.0.0.1 |
| 8000 | gui (fdctl) | 0.0.0.0 |
| 7999 | metric (fdctl) | 0.0.0.0 |
| 8081 | solana-mc | * |
| 2020 | fluent-bit | 0.0.0.0 |
| 9100/9115 | node_exporter / blackbox_exporter | |
| 4330, 44321-44323 | PCP | |

## UFW — ranges Solana

- `10000:12000/tcp+udp` Anywhere — gossip/QUIC do validador
- `8001/udp`, `9010/udp` Anywhere
- `8080:8085/tcp` — RPC restrito a peers (AWS EC2 us-east-2/eu-west-1 + 10.0.0.0/8)
- `22/tcp` — somente bastion
- SSH: ProxyCommand via bastion + `-F` explícito no ProxyCommand (ver pitfall no senseinode-remote-ops)

## Health checks RPC (localhost:8899)

```bash
curl -s http://127.0.0.1:8899 -X POST -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"getHealth"}'
# → {"jsonrpc":"2.0","result":"ok","id":1}

# getSlot → slot atual
# getIdentity → identity pubkey
# getVoteAccounts → activatedStake (SOL = valor/1e9), lastVote, rootSlot, commission, delinquent count
```

Validador saudável = getHealth ok, lastVote ~= slot atual, delinquent 0.

## Storage (3 NVMe dedicados)

- `/` — root (nvme2n1p2, ~879G)
- `/var/lib/fogo/data` — chaindata/ledger (~2.9T)
- `/var/lib/fogo/accountsnaps` — account snapshots (~2.9T)

## Crontabs Ansible típicos (root)

- `certbot -q renew` 14:00 diário
- `/opt/blocklist/blocklist_bouncer.sh` + `xl_blocklist_bouncer.sh` (horários 0-23)
- rbarbosa/fogo: vazios

## Achados comuns

- Load médio alto (20+) é baseline do Firedancer (316 tasks, 33.6G RAM, anos de CPU acumulada) — não é incidente
- sSMTP "Unable to locate mail" = MTA não configurado, baixa prioridade
- UFW BLOCK constante de scanners = normal em servidor público
- Swap parcialmente usado com validador ativo — monitorar, não alarmar
