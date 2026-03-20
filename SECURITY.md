# Security Policy

## Supported Versions

| Version | Supported |
|---|---|
| 0.1.x (Step 1) | ✅ Active development |

---

## Reporting a Vulnerability

**Please do not report security vulnerabilities through public GitHub issues.**

Instead, report them privately via one of these methods:

- **GitHub Security Advisories**: [Report a vulnerability](https://github.com/iSysForge/decodgear/security/advisories/new)
- **Email**: security@isysforge.com *(replace with your actual address)*

### What to include

- A clear description of the vulnerability
- Steps to reproduce
- Potential impact
- Any suggested fix (optional)

### Response timeline

- **Acknowledgement**: within 72 hours
- **Assessment**: within 7 days
- **Fix or mitigation**: within 30 days for critical issues

---

## Security Design

decodGear is designed as a **fully local tool**. Its security posture:

| Control | Description |
|---|---|
| **No cloud calls** | All processing runs on your machine; no data is sent externally |
| **Local binding** | API server binds to `127.0.0.1` only by default — not accessible over the network |
| **No telemetry** | No analytics, crash reporting, or usage data collected |
| **Index exclusions** | `.decodgearignore` file prevents secrets and credentials from being indexed |
| **Path traversal protection** | `/api/file/{path}` endpoint restricts access to indexed directories only |
| **Optional auth token** | REST API can be protected with a bearer token via `DECODGEAR_TOKEN` env var |

---

## Known Limitations

- Symbol cross-reference is **syntactic only** (tree-sitter) — not type-aware
- ripgrep full-text search runs on the **live filesystem** — results may differ from the index if files were modified since last reindex
- SQLite index file (`data/index.db`) contains file paths and symbol names from indexed source code — protect it accordingly

---

## Dependency Security

This project uses [Dependabot](https://docs.github.com/en/code-security/dependabot) for automated dependency vulnerability alerts. Security patches to dependencies are prioritised.
