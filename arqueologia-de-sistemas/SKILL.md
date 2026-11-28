---
name: arqueologia-de-sistemas
description: Metodologia completa de reconhecimento e análise de servidores — portas, processos, logs, firewall, controle de acesso. Gera relatório PDF consolidado.
version: 1.1.0
author: Gabi (sensei-node)
tags: [recon, server-audit, ssh, security, forensics, pdf-report]
---

# Arqueologia de Sistemas

Skill de reconhecimento operacional para novos servidores. Realiza varredura completa de portas, processos, logs, firewall, controle de acesso e gera relatório PDF criptografado.

## Gatilho

Use quando o usuário pedir para "analisar servidor", "fazer levantamento", "reconhecimento", "auditar", "arqueologia", ou ao receber acesso a um servidor novo sem contexto prévio.

## Pré-requisitos

- SSH config com Host alias e ProxyCommand (bastion)
- Chave privada com permissão 600
- Acesso sudo no servidor remoto (para logs, UFW, journalctl)
- GPG public key do usuário para criptografar o PDF final
- fpdf2 instalado: `uv pip install fpdf2`

## Workflow Padrão (11 etapas)

### Passo 0 — Identificar host desconhecido (IP fora da infra)

Quando o IP **não está no SSH config** e o usuário pede arqueologia, identificar ANTES de tentar conexão:

1. **Geo/ASN** — `curl -s "http://ip-api.com/json/<ip>?fields=status,country,regionName,city,isp,org,as,reverse,proxy,hosting"` → provedor, país, se é datacenter/proxy
2. **Provedores internos** — Latitude.sh: `scripts/latitudesh-inventory.py search-ip --ip <ip>`; OVH/outros se aplicável
3. **Operations Panel (Strapi)** — login (vault `operations.amanode.com`) + `GET /server-machines?_where[ip]=<ip>` (e `_where[ip_contains]=<prefixo>`); ver skill `senseinode-remote-ops` ref `operations-panel-access.md`
4. **Zabbix** — `host_get` ativos → `configuration_export` (hosts normais) + item `ipinfo.getdata` (hosts discovery flags=4); ver skill `senseinode-zabbix-mcp`
5. **SSH config** — `grep <ip>` no config de profiles

**Todos negativos = host NÃO está na infra** — registrar como fact e perguntar ao operador (pode ser servidor novo a onboard). Se o operador mandar acessar mesmo assim, testar usuários comuns via bastion (rbarbosa, rickk, ubuntu, root) com a chave do profile e BatchMode.

Caso real 2026-08-10: IP 64.130.44.167 → TeraSwitch (AS20326, Tóquio), vazio em Latitude.sh/Strapi/Zabbix/SSH config; acesso com user `rbarbosa` via bastion revelou `m-ter-fogoval-tyo2-02`, validador Solana Firedancer (Fogo, rank #4).

### 1. Dados Gerais do Sistema

```bash
ssh -o ProxyCommand="ssh -F <config> -q <bastion> -W %h:%p 2>/dev/null" -i <key> -o StrictHostKeyChecking=accept-new <user>@<ip> \
  "hostname && whoami && uname -a && uptime && cat /etc/os-release"
```

| Coletar | Comando |
|---------|---------|
| OS + versão | `cat /etc/os-release`, `lsb_release -a` |
| Kernel | `uname -a` |
| Uptime + load | `uptime` |
| Hostname real | `hostname` |

### 2. Portas TCP Abertas + Processos

```bash
sudo ss -tlnp
```

Mapear: porta → processo → PID → endereço de escuta. Destacar portas críticas (validador, RPC, node_exporter, etc.)

> 💡 Se o host for validador Solana (Firedancer/Agave), ver `references/solana-firedancer-profile.md` para o perfil típico (binários, portas, UFW, queries RPC de saúde).

### 3. Processos em Execução

```bash
ps aux --no-headers | wc -l                           # total
ps aux --no-headers --sort=-%mem | head -10           # top por memória
```

Identificar processos do protocolo (ex: monad, geth, lighthouse) e consumos anômalos.

### 4. Pacotes Instalados

```bash
dpkg -l | wc -l                        # total
dpkg -l | grep -i <protocolo>          # pacotes do protocolo
```

Verificar se binários foram instalados via apt ou manualmente (em `/usr/local/bin/`).

### 5. Últimos Usuários

```bash
last -n 30          # sessões recentes
lastlog             # todos os usuários
```

Identificar: acessos suspeitos, IPs não autorizados, usuários que nunca logaram.

### 6. Disco e Memória

```bash
df -h               # espaço em disco
df -i               # inodes
free -h             # RAM + swap
```

### 7. Serviços Systemd Ativos

```bash
systemctl list-units --type=service --state=running --no-pager --no-legend
```

Listar todos os daemons. Identificar serviços do protocolo, monitoramento, segurança.

### 8. Firewall (UFW)

```bash
sudo ufw status verbose
```

Analisar: política padrão, portas liberadas, origens permitidas. Sinalizar portas abertas para Anywhere.

### 8.5 Verificação de Origem de IPs no UFW

Quando o UFW lista IPs específicos como origem, investigar cada um:

```bash
# Tenta whois (pode nao estar instalado)
whois <ip> | grep -iE '^(Organization|OrgName|NetName|descr|Country|owner|role)'

# Fallback: ip-api.com (gratuito, sem API key)
curl -s "http://ip-api.com/json/<ip>?fields=status,country,regionName,city,isp,org,as,reverse"
```

Para varios IPs:
```bash
for ip in <ip1> <ip2> <ip3>; do
  curl -s "http://ip-api.com/json/$ip?fields=status,country,regionName,city,isp,org,as,reverse"
  echo
done
```

Interpretar: AWS EC2 usa prefixos (eu-west-1, us-east-2). Cherry Servers, Latitude.sh tem ranges proprios. RPC consumers geralmente sao AWS EC2.

Detalhes e batch commands em `references/ip-lookup-techniques.md`.

### 9. Análise de Logs

#### auth.log — acessos SSH
```bash
sudo tail -100 /var/log/auth.log
sudo zgrep 'Failed password' /var/log/auth.log* | awk '{print $1,$2,$3,$11,$13}' | sort | uniq -c | sort -rn | head -20
```

#### fail2ban — bloqueios
```bash
sudo fail2ban-client status sshd
```

#### UFW BLOCK — scanners ativos
```bash
sudo dmesg -T --level=err,warn | grep 'UFW BLOCK' | tail -30
```

#### Logs da aplicação (ex: monad)
```bash
sudo journalctl -u <servico> --no-pager -n 20
```

#### Erros no journal
```bash
sudo journalctl -p err --no-pager -n 20
```

### 10. Controle de Acesso

| Ferramenta | Comando de verificação |
|------------|------------------------|
| SSH config | `sudo grep -E '^(PermitRootLogin|PasswordAuthentication|PubkeyAuthentication|Port|MaxAuthTries)' /etc/ssh/sshd_config` |
| Bastion | Verificar config ssh (ProxyCommand, IP restrito no UFW) |
| AWS SSM Agent | `sudo systemctl status amazon-ssm-agent` |
| Fail2ban | `sudo fail2ban-client status` |
| strongSwan/IPsec | `sudo ipsec status` |
| Wazuh | `sudo systemctl status wazuh-agent` |
| sudoers | `sudo grep -v '^\s*#' /etc/sudoers | grep -v '^\s*$'` + `ls /etc/sudoers.d/` |
| Teleport | `which teleport || echo "Nao instalado"` |
| Node Exporter | `sudo systemctl status node_exporter` |

### 11. Crontabs e Agendamentos

```bash
# Crontab de usuarios
sudo crontab -l                          # root
for u in ubuntu monad rbarbosa; do
  sudo crontab -u $u -l 2>/dev/null || echo "(vazio)"
done

# System crontabs
cat /etc/crontab
ls -la /etc/cron.d/
for f in /etc/cron.d/*; do echo "== $f =="; cat "$f"; done

# Diretorios cron
ls /etc/cron.hourly/ /etc/cron.daily/ /etc/cron.weekly/
```

⚠️ **Pitfall**: loops com `for` dentro de SSH inline podem quebrar por escape de quotes. Para comandos complexos, prefira chamadas SSH separadas ou um script temporario.

Documentar: total de jobs, responsavel (Ansible vs manual), scripts referenciados, legitimidade.

Checklist completo em `references/crontab-analysis.md`.

### 12. Achados de Segurança

Identificar e documentar:
- 🔴 Senhas/keys expostas em CLI de processos (ex: `--keystore-password`)
- 🟡 Portas abertas para Anywhere
- 🟡 Consumo anômalo de recursos (ex: SSM Agent com memory leak)
- 🟡 Grupos sudo NOPASSWD sem justificativa
- ℹ️ Erros não críticos (ex: sSMTP sem MTA)

## Perfis de Host Conhecidos

Ao identificar o papel do host cedo (ex: validador Solana Firedancer, RPC, oracle), consulte o perfil correspondente em `references/` para saber quais processos, portas, regras UFW e health checks são ESPERADOS — acelera a arqueologia e evita falso-positivos:

- `references/solana-firedancer-validator.md` — validador Solana com Firedancer (caso real: m-ter-fogoval-tyo2-02, Fogo Validator, TeraSwitch Tokyo)

## Geração de Relatório PDF

Usar `senseinode-ops-artifacts` skill para gerar PDF via fpdf2 + DejaVu fonts.

### Estrutura do PDF

1. Capa + Resumo Executivo
2. Dados Gerais (hostname, OS, kernel, uptime)
3. Portas TCP (tabela)
4. Processos (top consumidores)
5. Pacotes Instalados
6. Últimos Usuários
7. Disco e Memória (tabelas)
8. Serviços Ativos (lista)
9. Firewall UFW (tabela de regras)
10. Origem dos IPs liberados (tabela + interpretacao)
11. Achados de Segurança (destaque visual)
12. Análise de Logs (auth, fail2ban, UFW blocks, aplicação, erros)
13. Controle de Acesso (matriz completa + recomendações)
14. Crontabs (root, usuarios, system, diarios/semanais)

### Criptografia

```bash
gpg --batch --yes --trust-model always --armor --encrypt \
  --recipient <email-do-usuario> \
  --output relatorio.pdf.asc relatorio.pdf
```

## Pitfalls Conhecidos

| Problema | Solução |
|----------|---------|
| `IdentityFile` relativo no ssh config não resolve com `-F` | Usar `-i <caminho-absoluto>` explicitamente |
| ProxyCommand falha com `Connection closed by UNKNOWN port 65535` (config não-default) | Passar `-F <config>` explícito DENTRO do ProxyCommand — ver senseinode-remote-ops |
| `gpg: command not found` / libgcrypt missing (container sem root) | Extrair gpg + libs de .debs com `dpkg-deb -x` + `LD_LIBRARY_PATH` — receita em `references/gpg-without-root.md` |
| Host novo identificado como validador Solana Firedancer | Ver `references/solana-firedancer-validator.md` para processos/portas/UFW/health checks esperados |
| Key permission denied | `chmod 600 <key>` |
| Bastion retorna "account not available" | Normal — conta de proxy sem shell |
| GPG "No assurance key belongs to user" | Usar `--trust-model always` |
| Caracteres Unicode/emoji quebram fonte Helvetica | Usar DejaVu TTF fonts |
| Triple-quote string colide com `"` no conteúdo | Quebrar linha antes do `"""` final |
| SSM Agent com 3.2GB RAM | Possível memory leak — reportar como achado |
| sSMTP "Unable to locate mail" | MTA não configurado — baixa prioridade |
| UFW BLOCK em dmesg | Normal para servidores públicos — o firewall está funcionando |
| For-loops complexos dentro de SSH inline quebram | Usar scripts separados ou comandos simples individuais |
| whois command not found | Instalar `apt install whois` ou usar ip-api.com como fallback |

## Handoff

Ao final, entregar:
1. PDF criptografado anexado na thread
2. Mensagem resumo com os principais achados
3. Registrar daily notes em `memory/YYYY-MM-DD.md`
4. Oferecer para salvar como skill se for primeira execução
