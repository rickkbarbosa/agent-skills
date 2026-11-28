# IP Origin Lookup — Técnicas

## ip-api.com (gratuito, sem API key)

```bash
curl -s "http://ip-api.com/json/<ip>?fields=status,country,regionName,city,isp,org,as,reverse"
```

Campos retornados:
- `status`: "success" ou "fail"
- `country`, `regionName`, `city`: localização geográfica
- `isp`, `org`: provedor + organização
- `as`: AS number
- `reverse`: PTR/reverse DNS

### Batch lookup

```bash
for ip in 34.254.70.223 52.213.253.29 84.32.32.227; do
  echo "==== $ip ===="
  curl -s "http://ip-api.com/json/$ip?fields=status,country,regionName,city,isp,org,as,reverse"
  echo
done
```

### Interpretação de resultados

| Range | Provedor | Regiões comuns |
|-------|----------|----------------|
| `3.x`, `18.x`, `34.x`, `52.x`, `63.x` | AWS EC2 | eu-west-1 (Dublin), us-east-2 (Ohio), us-east-1 (Virginia) |
| `84.32.32.x` | Cherry Servers / IPXO | Chicago (Illinois) |
| `143.x`, `45.x` | Latitude.sh | São Paulo, EUA, Europa |

### Padrões para RPC nodes

- IPs de RPC consumers geralmente são AWS EC2 em regiões variadas
- Listas de permissão para validadores costumam ter múltiplos IPs de uma mesma região
- Porta 8080 (RPC) raramente fica aberta para qualquer IP — verificar se é intencional

## whois (nativo)

```bash
# Instalar caso nao exista
sudo apt install -y whois

# Consultar
whois 34.254.70.223 | grep -iE '^(Organization|OrgName|NetName|descr|Country|owner|inetnum|route|origin|AS)'
```

## AWS IP Ranges (offline)

```bash
# Baixar ranges oficiais
curl -s https://ip-ranges.amazonaws.com/ip-ranges.json | \
  jq '.prefixes[] | select(.ip_prefix | startswith("34.")) | {ip_prefix, region, service}'
```
