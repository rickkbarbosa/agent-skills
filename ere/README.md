# ERE — Editorial Refinement Engine

Skill para o Hermes Agent que transforma texto gerado por LLMs em conteúdo editorialmente refinado.

## O que faz

- **Preserva fatos:** entidades, números, datas e citações são congelados antes da transformação
- **Aplica motores editoriais:** estilo, estrutura, ritmo, léxico, conectores, introdução, contexto
- **Remove padrões de IA:** 33 padrões catalogados (clichês, repetições, linguagem mecânica)
- **Métricas quantitativas:** readability (Flesch), diff, composite quality score
- **5 perfis:** default (jornalístico), technical, corporate, creative, minimal

## Diferença do humanizer tradicional

O humanizer original foca em remover padrões de detecção de IA. O ERE vai além: aplica
técnicas editoriais reais (variação de ritmo, estrutura de parágrafos, riqueza lexical)
para produzir texto com qualidade de editor humano — não apenas "indetectável".

## Instalação

```bash
# Copiar para o diretório de skills do Hermes
cp -r ere/ ~/.hermes/skills/ere/
```

## Uso

```
ERE: refina este texto com perfil default
[texto]

ERE: perfil technical, nível 40
[texto técnico]

ERE: refina e analisa
[texto]
```

## Estrutura

```
ere/
├── SKILL.md                    # Instruções para o agente
├── scripts/
│   └── ere.py                 # Análise quantitativa
├── profiles/
│   └── default.yaml            # Perfis editoriais (5 perfis)
├── references/
│   ├── patterns.md             # Catálogo de 33 padrões IA
│   └── ERE.md                  # SDD original (referência)
└── README.md
```

## Requisitos

- Python 3.10+ (stdlib apenas — sem dependências externas)
- Hermes Agent ou qualquer harness que suporte skills em Markdown

## Licença

MIT — mesmo modelo do humanizer original.
