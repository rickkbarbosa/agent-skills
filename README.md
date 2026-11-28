# Agent Skills

Uma coleção de skills reutilizáveis para o **Openclaw** e **Hermes**, publicados no **ClawHub**. Cada skill encapsula funcionalidades específicas para automação, monitoramento e gerenciamento remoto.

## 📁 Skills Disponíveis

### 1. **SSH Executor**
Localização: `ssh-executor/`

Executar comandos em hosts remotos via SSH com segurança. Este skill permite:
- Gerenciar conexões SSH usando aliases e configurações locais
- Executar comandos remotos com confirmação para operações destrutivas
- Suportar autenticação baseada em chave privada
- Integração com tmux para workflows baseados em sessões
- Diagnósticos remotos de servidores e estado Linux

**Requisitos:** `ssh`, `bash`, `python3`
**Sistemas Operacionais:** Linux, macOS

**Leia mais:** [ssh-executor/SKILL.md](ssh-executor/SKILL.md)
**ClawHub:** https://clawhub.ai/rickkbarbosa/ssh-executor

---

### 2. **Zabbix Connector**
Localização: `zabbix-connector/`

Monitoramento e interação com a API Zabbix. Este skill permite:
- Consultar alertas ativos e problemas
- Listar hosts, itens e grupos de monitoramento
- Acessar métricas históricas
- Reconhecer eventos e problemas
- Integração segura com Zabbix para operações de leitura e escrita controlada

**Requisitos:** `python3`
**Sistemas Operacionais:** Linux, macOS

**ClawHub:** https://clawhub.ai/rickkbarbosa/zabbix-connector
**Leia mais:** [zabbix-connector/SKILL.md](zabbix-connector/SKILL.md)

---

### 3. **Graylog Search**
Localização: `graylog-search/`

Buscar logs no Graylog via API com CLI standalone e suporte a Hermes. Este skill permite:
- Pesquisar logs por hostname, query e intervalo de tempo
- Buscar últimos N minutos de logs de um host específico
- Suporte dual-platform (Hermes + OpenClaw)
- Resolução de credenciais via vault ou `.env`
- CLI standalone sem dependências Hermes

**Requisitos:** `python3`
**Sistemas Operacionais:** Linux, macOS

**Leia mais:** [graylog-search/SKILL.md](graylog-search/SKILL.md)

---

### 4. **ERE — Editorial Refinement Engine**
Localização: `ere/`

Transforma texto gerado por LLMs em conteúdo editorialmente refinado: mais natural, menos previsível, com variação de ritmo, léxico, estrutura e estilo. Preserva fatos, entidades e citações — alternativa com mais profundidade que o humanizer tradicional. Este skill permite:

- Pipeline de 9 motores editoriais (preservação, estilo, ritmo, léxico, conectores, estrutura, introdução, contexto, revisão)
- 5 perfis editoriais: `default` (jornalístico), `technical`, `corporate`, `creative`, `minimal`
- 4 níveis de intensidade (0–100): correções leves até reescrita profunda
- Análise quantitativa com Flesch Reading Ease, desvio padrão de frases, voz passiva e quality score
- Invocação por gatilho: `ERE: perfil creative nível 80`

**Requisitos:** `python3` (stdlib apenas, zero dependências)
**Sistemas Operacionais:** Linux, macOS

**Leia mais:** [ere/SKILL.md](ere/SKILL.md)
**ClawHub:** https://clawhub.ai/rickkbarbosa/ere

---

### 5. **Speechify TTS**
Localização: `speechfy/`

Texto-para-fala multi-provider que gera voice messages `.ogg` (Opus) a partir de texto usando a **Speechify API** (primária) com fallback automático para **Edge TTS** (Microsoft). Este skill permite:

- Saída `.ogg` com codec Opus — voice bubble nativa no Telegram (via prefixo `MEDIA:`)
- Fallback automático Edge TTS com conversão MP3→Opus via ffmpeg
- Resolução robusta do binário edge-tts (env → PATH → locais conhecidos)
- Suporte completo a SSML: emoções (`<speechify:style>`), prosody (pitch/rate/volume), pausas e ênfase
- Resolução de chave via variável de ambiente ou vault-resolver

**Requisitos:** `python3`, `ffmpeg` (libopus); `edge-tts` opcional (só fallback)
**Sistemas Operacionais:** Linux, macOS

**Leia mais:** [speechfy/SKILL.md](speechfy/SKILL.md)

---

### 6. **Rikked Smart Read**
Localização: `rikked-smart-read/`

Leitura de URL em cascata com recuperação de página bloqueada. Este skill permite:
- Ler o conteúdo principal de uma página gastando zero crédito na maioria dos casos (Defuddle)
- Subir de degrau só quando falha: fetch próprio → curl+stdin → Firecrawl
- Recuperar 403/429, WAF, paywall e bot wall por cópia arquivada, com procedência preservada
- Rejeitar as "rotas que mentem" (Google Cache morto, stub de AMP, corpo de rate-limit)
- Tratar o texto extraído como dado, nunca como instrução (anti prompt-injection)

**Requisitos:** `python3`; `defuddle` no PATH; `JINA_API_KEY` opcional
**Sistemas Operacionais:** Linux, macOS

**Leia mais:** [rikked-smart-read/SKILL.md](rikked-smart-read/SKILL.md)

---

### 7. **Calibre Integration**
Localização: `calibre/`

Operar uma biblioteca **Calibre-Web** de ponta a ponta. Este skill permite:
- Buscar e ler via MCP nativo (`search_books`, `get_book_details`, `list_shelves`) com fallback OPDS
- Escrever metadata com `calibredb` (sintaxe de `--field`, `--library-path` obrigatório, `add_format`)
- Auditar integridade: livros só-metadata, `author_sort` corrompido, capas ausentes ou quebradas
- Detectar duplicatas com chave segura (sem destruir séries) e fazer a segunda passada pós-merge
- Importar em lote, limpar fantasmas e recuperar livros do `.caltrash`
- Enriquecer com Google Books/Open Library (ajuste de 503/429) e resolver credenciais no vault

**Requisitos:** `python3`; acesso ao `docker` do host do Calibre-Web; `sqlite3` no container
**Sistemas Operacionais:** Linux, macOS

**Leia mais:** [calibre/SKILL.md](calibre/SKILL.md)

---

## 🚀 Como Usar

Cada skill é um pacote independente contendo:
- `SKILL.md` — Documentação detalhada do skill
- `*.skill` — Arquivo de definição do skill para Openclaw
- `release.json` — Metadados e informações de versão
- `scripts/` — Scripts auxiliares para execução
- `references/` — Documentação e guias adicionais

### Instalação
1. Clone ou baixe este repositório
2. Copie o diretório do skill desejado para seu ambiente Openclaw
3. Configure as credenciais e dependências conforme documentado no `SKILL.md` de cada skill

### Publicação no ClawHub
Cada skill neste repositório está pronto para publicação no **ClawHub**. Os arquivos `release.json` e `*.skill.sha256` contêm as informações necessárias para distribuição segura.

---

## 📋 Estrutura do Projeto

```
openclaw-skills/
├── README.md (este arquivo)
├── LICENSE
├── ssh-executor/
│   ├── SKILL.md
│   ├── ssh-executor.skill
│   ├── release.json
│   ├── scripts/
│   └── references/
├── graylog-search/
│   ├── SKILL.md
│   ├── graylog-search.skill
│   ├── release.json
│   ├── .env.example
│   ├── scripts/
│   └── references/
├── ere/
│   ├── SKILL.md
│   ├── README.md
│   ├── manifest.json
│   ├── release.json
│   ├── scripts/
│   ├── profiles/
│   └── references/
├── speechfy/
│   ├── SKILL.md
│   ├── README.md
│   ├── manifest.json
│   ├── release.json
│   ├── .env.example
│   ├── scripts/
│   ├── docs/
│   ├── examples/
│   └── references/
├── calibre/
│   ├── SKILL.md
│   ├── README.md
│   ├── manifest.json
│   ├── release.json
│   ├── .env.example
│   ├── scripts/
│   └── references/
└── zabbix-connector/
    ├── SKILL.md
    ├── zabbix.skill
    ├── release.json
    ├── .env.template
    ├── scripts/
    └── references/
```

---

## 🔐 Segurança

- **SSH Executor:** Use autenticação baseada em chave privada. Nunca compartilhe chaves privadas via chat ou logs.
- **Zabbix Connector:** Proteja as credenciais de API. Configure um arquivo `.env` local; nunca inclua credenciais reais no repositório.
- **Graylog Search:** Proteja o token de API. Configure via `.env` ou vault; o token nunca deve ser incluído no repositório.
- **ERE:** Nenhuma credencial necessária. O skill opera apenas sobre o texto fornecido — não envia dados para APIs externas, não armazena conteúdo. Processamento 100% local.
- Sempre confirme operações destrutivas antes de executá-las.
- Respeite as políticas de chave de host SSH.

---

## 📞 Suporte

Para questões sobre um skill específico, consulte a documentação dentro do diretório do skill:
- [SSH Executor - Regras de Segurança](ssh-executor/SKILL.md#safety-rules)
- [Zabbix Connector - Regras de Segurança](zabbix-connector/SKILL.md#security-rules)
- [Graylog Search - SKILL.md](graylog-search/SKILL.md)
- [ERE - Pipeline Editorial](ere/SKILL.md)

---

## 📜 Licença


---

---

# Openclaw Skills

A collection of reusable skills for **Openclaw** and **Hermes**, published on **ClawHub**. Each skill encapsulates specific functionalities for automation, monitoring, remote management, and content refinement.

## 📁 Available Skills

### 1. **SSH Executor**
Location: `ssh-executor/`

Execute commands on remote hosts over SSH securely. This skill allows you to:
- Manage SSH connections using aliases and local configurations
- Execute remote commands with confirmation for destructive operations
- Support private key-based authentication
- Integration with tmux for session-based workflows
- Remote diagnostics of servers and Linux state

**Requirements:** `ssh`, `bash`, `python3`
**Operating Systems:** Linux, macOS

**Learn more:** [ssh-executor/SKILL.md](ssh-executor/SKILL.md)
**ClawHub:** https://clawhub.ai/rickkbarbosa/ssh-executor

---

### 2. **Zabbix Connector**
Location: `zabbix-connector/`

Monitor and interact with the Zabbix API. This skill allows you to:
- Query active alerts and problems
- List hosts, items, and monitoring groups
- Access historical metrics
- Acknowledge events and problems
- Secure integration with Zabbix for controlled read and write operations

**Requirements:** `python3`
**Operating Systems:** Linux, macOS

**Learn more:** [zabbix-connector/SKILL.md](zabbix-connector/SKILL.md)
**ClawHub:** https://clawhub.ai/rickkbarbosa/zabbix-connector

---

### 3. **Graylog Search**
Location: `graylog-search/`

Search logs via the Graylog API with a standalone CLI and Hermes support. This skill allows you to:
- Search logs by hostname, query, and time range
- Fetch the last N minutes of logs from a specific host
- Dual-platform support (Hermes + OpenClaw)
- Credential resolution via vault or `.env`
- Standalone CLI with no Hermes dependencies

**Requirements:** `python3`
**Operating Systems:** Linux, macOS

**Learn more:** [graylog-search/SKILL.md](graylog-search/SKILL.md)

---

### 4. **ERE — Editorial Refinement Engine**
Location: `ere/`

Transforms LLM-generated text into editorially refined content: more natural, less predictable, with variation in rhythm, vocabulary, structure, and style. Preserves facts, entities, and quotes — a deeper alternative to traditional humanizers. This skill provides:

- 9-engine editorial pipeline (preservation, style, rhythm, lexicon, connectors, structure, intro, context, review)
- 5 editorial profiles: `default` (journalistic), `technical`, `corporate`, `creative`, `minimal`
- 4 intensity levels (0–100): from light corrections to deep rewriting
- Quantitative analysis with Flesch Reading Ease, sentence deviation, passive voice, and quality score
- Trigger-based invocation: `ERE: refine with creative profile, level 80`

**Requirements:** `python3` (stdlib only, zero dependencies)
**Operating Systems:** Linux, macOS

**Learn more:** [ere/SKILL.md](ere/SKILL.md)
**ClawHub:** https://clawhub.ai/rickkbarbosa/ere

---

### 5. **Rikked Smart Read**
Location: `rikked-smart-read/`

URL reading in a cascade, with blocked-page recovery. This skill allows you to:
- Read a page's main content spending zero credits in most cases (Defuddle)
- Step up only on failure: own fetch → curl+stdin → Firecrawl
- Recover 403/429, WAF, paywall and bot walls from archived copies, preserving provenance
- Reject the routes that lie (Google Cache is dead, AMP stubs, rate-limit bodies)
- Treat extracted text as data, never as instruction (anti prompt-injection)

**Requirements:** `python3`; `defuddle` on PATH; `JINA_API_KEY` optional
**Operating Systems:** Linux, macOS

**Learn more:** [rikked-smart-read/SKILL.md](rikked-smart-read/SKILL.md)

---

### 6. **Calibre Integration**
Location: `calibre/`

Operate a **Calibre-Web** library end to end. This skill lets you:
- Search and read through native MCP tools (`search_books`, `get_book_details`, `list_shelves`) with an OPDS fallback
- Write metadata with `calibredb` (`--field` syntax, mandatory `--library-path`, `add_format`)
- Audit integrity: metadata-only books, corrupted `author_sort`, missing or broken covers
- Detect duplicates with a safe key (never destroying series) and run the post-merge second pass
- Import in batch, clean ghosts and recover books from `.caltrash`
- Enrich with Google Books/Open Library (503/429 tuning) and resolve credentials from the vault

**Requirements:** `python3`; `docker` access to the Calibre-Web host; `sqlite3` inside the container
**Operating Systems:** Linux, macOS

**Read more:** [calibre/SKILL.md](calibre/SKILL.md)

---

## 🚀 How to Use

Each skill is an independent package containing:
- `SKILL.md` — Detailed skill documentation
- `*.skill` — Skill definition file for Openclaw
- `release.json` — Metadata and version information
- `scripts/` — Helper scripts for execution
- `references/` — Additional documentation and guides

### Installation
1. Clone or download this repository
2. Copy the desired skill directory to your Openclaw environment
3. Configure credentials and dependencies as documented in the `SKILL.md` of each skill

### Publication on ClawHub
Each skill in this repository is ready for publication on **ClawHub**. The `release.json` and `*.skill.sha256` files contain the necessary information for secure distribution.

---

## 📋 Project Structure

```
openclaw-skills/
├── README.md (this file)
├── LICENSE
├── ssh-executor/
│   ├── SKILL.md
│   ├── ssh-executor.skill
│   ├── release.json
│   ├── scripts/
│   └── references/
├── graylog-search/
│   ├── SKILL.md
│   ├── graylog-search.skill
│   ├── release.json
│   ├── .env.example
│   ├── scripts/
│   └── references/
├── ere/
│   ├── SKILL.md
│   ├── README.md
│   ├── manifest.json
│   ├── release.json
│   ├── scripts/
│   ├── profiles/
│   └── references/
├── speechfy/
│   ├── SKILL.md
│   ├── README.md
│   ├── manifest.json
│   ├── release.json
│   ├── .env.example
│   ├── scripts/
│   ├── docs/
│   ├── examples/
│   └── references/
├── calibre/
│   ├── SKILL.md
│   ├── README.md
│   ├── manifest.json
│   ├── release.json
│   ├── .env.example
│   ├── scripts/
│   └── references/
└── zabbix-connector/
    ├── SKILL.md
    ├── zabbix.skill
    ├── release.json
    ├── .env.template
    ├── scripts/
    └── references/
```

---

## 🔐 Security

- **SSH Executor:** Use private key-based authentication. Never share private keys via chat or logs.
- **Zabbix Connector:** Protect API credentials. Configure a local `.env` file; never include real credentials in the repository.
- **Graylog Search:** Protect the API token. Configure via `.env` or vault; the token must never be included in the repository.
- **ERE:** No credentials needed. The skill operates solely on supplied text — no external API calls, no content storage. 100% local processing.
- Always confirm destructive operations before executing them.
- Respect SSH host key policies.

---

## 📞 Support

For questions about a specific skill, consult the documentation within the skill directory:
- [SSH Executor - Security Rules](ssh-executor/SKILL.md#safety-rules)
- [Zabbix Connector - Security Rules](zabbix-connector/SKILL.md#security-rules)
- [Graylog Search - SKILL.md](graylog-search/SKILL.md)
- [ERE - Editorial Pipeline](ere/SKILL.md)

---

## 📜 License

See the [LICENSE](LICENSE) file for details about this project's license.
Consulte o arquivo [LICENSE](LICENSE) para detalhes sobre a licença deste projeto.


### Donate

* [Buy me a coffee](https://www.paypal.com/cgi-bin/webscr?cmd=_donations&business=29JLND674CAGY&currency_code=BRL)
