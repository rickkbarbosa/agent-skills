# Crontab Analysis — Checklist

## O que verificar

### 1. Root crontab
```bash
sudo crontab -l
```
Jobs do root geralmente são de manutenção (backup, blocklists, limpeza). Verificar:
- Scripts referenciados existem? `ls -la /caminho/do/script.sh`
- São gerenciados por Ansible? Procurar comentário `#Ansible:`
- Legitimidade: conhece o propósito de cada script?

### 2. Usuários do sistema
```bash
sudo crontab -u <usuario> -l 2>/dev/null || echo "(vazio)"
```
Verificar usuários relevantes: ubuntu, monad/geth/lighthouse (usuário do protocolo), rbarbosa/operador.

### 3. System crontabs (/etc/cron.d/)
```bash
ls -la /etc/cron.d/
for f in /etc/cron.d/*; do echo "== $f =="; cat "$f"; done
```
Jobs comuns legítimos:
- `e2scrub_all` — verificação de corrupção ext4
- `fstrim-weekly` — TRIM em SSDs
- `sysstat` — coleta SAR a cada 10 min
- `certbot` — renovação de certificados SSL (se presente)

### 4. Cron diretórios
```bash
ls /etc/cron.hourly/ /etc/cron.daily/ /etc/cron.weekly/
```
Scripts comuns legítimos:
- `logrotate` — rotação de logs
- `rkhunter` — verificação de rootkits
- `apt-compat`, `dpkg` — limpeza de cache apt
- `man-db` — atualização de man pages

## Sinais de alerta

| Sinal | O que indica |
|-------|-------------|
| Scripts em `/tmp/` ou `/dev/shm/` | Possível malware |
| Download + execução (wget/curl pipe) | Possível backdoor |
| Ofuscação (base64, hex, reversing) | Definitivamente malicioso |
| Jobs que enviam dados para IPs externos | Data exfiltration |
| Crontab de usuário inesperado (www-data, nobody) | Web shell |

## Formato de documentação (para o PDF)

- Root crontab: tabela com horário, comando, descrição
- Usuários: listar quais têm e quais não têm
- System: tabela com arquivo, horário, comando
- Cron diretórios: categorias (daily/weekly) com lista de scripts
- Total estimado de jobs
- Responsável: Ansible vs manual
