# AGENTS.md — ERE Workspace Rules

This directory contains the **ERE (Editorial Refinement Engine)** skill — a
9-stage pipeline that turns LLM text into quality editorial prose, preserving
facts, entities and quotes. Trilingual: English, Portuguese (pt-BR) and
Spanish (LATAM). / Este diretório contém a skill **ERE (Editorial Refinement
Engine)** — um pipeline de 9 etapas para transformar texto de LLM em prosa
editorial de qualidade, preservando fatos, entidades e citações. Trilíngue:
inglês, português (pt-BR) e espanhol (LATAM).

## What this repo is / O que é este repositório

- `SKILL.md` — full pipeline instructions for the agent / instruções completas do pipeline para o agente
- `scripts/ere.py` — quantitative analysis (Python stdlib, zero deps) / análise quantitativa (stdlib Python, zero deps)
- `profiles/default.yaml` — 5 configurable editorial profiles / 5 perfis editoriais configuráveis
- `references/patterns.md` — 33 "AI writing" patterns to avoid / 33 padrões de "AI writing" a evitar
- `references/writing-principles.md` — classics' writing principles (Gopen & Swan, Strunk & White, Othon Garcia) / princípios dos clássicos de escrita
- `references/portuguese-writing-principles.md` — pt-BR specific language rules (Othon Garcia) / regras específicas do português pt-BR
- `references/spanish-writing-principles.md` — Spanish (LATAM) specific language rules (Martín Vivaldi) / regras específicas do espanhol (Martín Vivaldi)
- `references/ERE.md` — SDD / architecture document / documento de arquitetura
- `CLAUDE.md` — context for Claude Code / Codex
- `README.md` — public documentation / documentação pública

## Rules when using this skill / Regras ao usar esta skill

1. **Never alter the reference files unnecessarily** — they are the skill's calibration source / **nunca altere os arquivos de referência sem necessidade** — são a fonte de calibração da skill.
2. **`ere.py` is read-only by design** (analyzes, never modifies text) / **o script `ere.py` é read-only por design** (analisa, não modifica texto).
3. **No secrets in this directory.** If the skill is distributed, credentials come via environment variables, never in files / **não armazene segredos** neste diretório.
4. **Language / idioma:** the skill instructions are trilingual (EN + PT + ES); the refinement target can be English, Portuguese or Spanish (LATAM). The pt-BR and ES catalogues are written in their own language because they describe that language's rules / as instruções são trilíngues (EN + PT + ES); o alvo do refinamento pode ser inglês, português ou espanhol (LATAM). Os catálogos pt-BR e ES são escritos no próprio idioma porque descrevem regras daquela língua.
5. If you find a bug in `ere.py`, fix it and add a test case — never remove functionality silently / ao encontrar um bug no `ere.py`, corrija e adicione um caso de teste — nunca remova funcionalidade silenciosamente.
6. **On doubt, ask — never infer / na dúvida, pergunte — nunca infira.** Ambiguous entity, unstated fact, inconclusive language probe or a forced language that contradicts the text: surface the doubt and ask the operator. The script reports this in `language_source` / `language_notes`; ignoring that note is the failure mode this rule exists to prevent / sigla ambígua, fato não dito, detecção inconclusiva ou idioma forçado que contradiz o texto: exponha a dúvida e pergunte. O script reporta isso em `language_source` / `language_notes`; ignorar esse aviso é exatamente a falha que esta regra evita.

## Distribution / Distribuição

A skill vive em quatro lugares e **nenhum deles se sincroniza sozinho** — não há
rsync neste host, então a cópia é manual:

| Local | Papel |
|-------|-------|
| `/opt/data/skills/ere` | fonte canônica (perfil default) |
| `/opt/data/profiles/geral/skills/ere` | cópia do perfil geral |
| `/opt/data/profiles/sensei-node/skills/ere` | cópia do perfil sensei-node |
| `/opt/data/projects/agent-skills/ere` | espelho versionado (remote `rickkbarbosa/agent-skills`) |

Ao alterar qualquer arquivo da skill: copiar os mesmos arquivos para as três
cópias, conferir com `diff -rq` (tem de sair vazio) e commitar só depois. Antes de
commitar, rodar `python3 scripts/ere.py analyze` e
`python3 scripts/check_fidelity.py --selftest` em pelo menos uma cópia — igualdade
de arquivos não prova que o código roda.

Não versionar pacotes gerados (`releases/*.zip`): são artefatos, ficam fora do
commit e fora da cópia de distribuição.

## Quick verification / Verificação rápida

```bash
python3 scripts/ere.py profile default   # JSON with the profile / deve imprimir JSON com o perfil
python3 scripts/ere.py analyze arquivo.txt  # quality metrics / métricas de qualidade
```

Both must exit with code 0 / ambos devem sair com exit code 0.
