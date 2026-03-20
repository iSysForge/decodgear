# Contributing to decodGear

Thank you for your interest in contributing! This document explains how to get started.

---

## Before You Start

- Check [existing issues](https://github.com/iSysForge/decodgear/issues) to avoid duplicating work
- For large changes, **open an issue first** to discuss the approach before writing code
- All contributions are made under the [Apache 2.0 License](LICENSE)

---

## Development Setup

```bash
git clone https://github.com/iSysForge/decodgear.git
cd decodgear
pip install -r requirements.txt
```

Place source code to index under `src/`, then:

```bash
python -m decodgear reindex
python -m decodgear serve
```

---

## How to Contribute

### 1. Fork & branch

```bash
git checkout -b feature/my-feature
# or
git checkout -b fix/my-bug-fix
```

### 2. Make your changes

- Keep changes focused — one feature or fix per PR
- Follow existing code style (no formatter enforced yet)
- Do not commit `data/`, `src/`, or `.claude/` directories

### 3. Test your changes

```bash
# Verify the indexer still works
python -m decodgear reindex

# Verify the API responds
curl http://localhost:8000/api/stats

# Verify the parser you changed
python3 -c "
from decodgear.parsers import parse_file
from pathlib import Path
result = parse_file(Path('src/your_test_file.py'), 'python')
print(result)
"
```

### 4. Open a Pull Request

- Target the `main` branch
- Write a clear title and description explaining **what** and **why**
- Reference any related issue: `Fixes #123`
- PRs require **1 approving review** before merging

---

## Contribution Areas

| Area | Description |
|---|---|
| **Language parsers** | Add or improve tree-sitter parsers under `decodgear/parsers/` |
| **Web UI** | Improve search UX, result display, file viewer |
| **REST API** | New endpoints, pagination, filtering |
| **CLI** | New commands or improved output formatting |
| **Performance** | Indexing speed, query optimization, SQLite tuning |
| **Documentation** | README improvements, usage examples |
| **Bug fixes** | Always welcome |

---

## Code Style Guidelines

- Python 3.10+ compatible
- Type hints on all public functions
- No external runtime dependencies beyond `requirements.txt`
- Parsers must never raise exceptions — always return `[]` on failure
- Security: never bind the API to `0.0.0.0` by default

---

## Reporting Bugs

Open a [GitHub Issue](https://github.com/iSysForge/decodgear/issues) with:
- decodGear version (`python -m decodgear --version`)
- Python version (`python --version`)
- OS and platform
- Steps to reproduce
- Expected vs actual behaviour

---

## Questions?

Open a [GitHub Discussion](https://github.com/iSysForge/decodgear/discussions) for general questions.
