# decodGear

**Intelligent local code & document search platform.**

decodGear is a fully local, Python-first tool for searching, navigating, and understanding large codebases. It indexes source code across multiple languages and exposes results via a Web UI, REST API, and CLI — with no data ever leaving your machine.

---

## Features

- **Full-text search** — fast regex/literal search across all file types via ripgrep
- **Symbol lookup** — find function, class, and method definitions using tree-sitter AST parsing
- **Cross-reference** — find all usages of any symbol across the codebase
- **Import analysis** — trace dependencies between modules
- **Multi-language** — Python, TypeScript/TSX, JavaScript, SQL, Shell, YAML, JSON, HTML/CSS, Markdown, Jupyter notebooks, GraphQL, protobuf, and more
- **Web UI** — lightweight browser interface at `http://localhost:8000`
- **REST API** — full API for scripting and automation
- **CLI** — terminal-first workflow

---

## Quick Start

### Requirements

- Python 3.10+
- [ripgrep](https://github.com/BurntSushi/ripgrep) (`brew install ripgrep`)

### Install

```bash
git clone https://github.com/iSysForge/decodgear.git
cd decodgear
pip install -r requirements.txt
```

### Index your code

Place your source code under `src/`, then run:

```bash
python -m decodgear reindex
```

### Start the server

```bash
python -m decodgear serve
```

Open **http://localhost:8000** in your browser.

---

## CLI Usage

```bash
# Full-text search
python -m decodgear search "process_data" --lang python

# Symbol lookup
python -m decodgear symbol MyClass

# Import analysis
python -m decodgear imports pandas

# Rebuild index
python -m decodgear reindex
```

---

## REST API

| Endpoint | Description |
|---|---|
| `GET /api/search?q=...` | Full-text search |
| `GET /api/symbol/{name}` | Symbol definitions + usages |
| `GET /api/files` | List indexed files |
| `GET /api/stats` | Index statistics |
| `POST /api/reindex` | Rebuild the index |
| `GET /docs` | Interactive Swagger UI |

---

## Supported Languages

| Language | Priority |
|---|---|
| Python | Must-have |
| TypeScript / TSX | Must-have |
| JavaScript | Must-have |
| YAML / JSON | Must-have |
| SQL | Must-have |
| Shell | Must-have |
| HTML / CSS | Must-have |
| Markdown | Must-have |
| Jupyter Notebooks | Must-have |
| GraphQL | Must-have |
| Protobuf | Must-have |
| C / C++ | Nice-to-have |

---

## Architecture

```
Source files
    └── Indexer (Python + tree-sitter)
         └── SQLite index
              └── FastAPI REST server
                   ├── Web UI
                   └── CLI
```

---

## Roadmap

- **Step 1** ✅ Code search engine — full-text, symbols, imports, Web UI, CLI
- **Step 2** — Document search (PDF, Word, HTML)
- **Step 3** — Local LLM integration (Ollama)
- **Step 4** — User context & domain Q&A

---

## License

Apache 2.0 — see [LICENSE](LICENSE).
