"""
decodGear Searcher — ripgrep full-text search + SQLite symbol/import queries.

All results are plain dicts for easy JSON serialisation.
"""

import json
import subprocess
import sys
from pathlib import Path
from typing import List, Dict, Any, Optional

from .db import get_connection, DB_PATH

# Maximum results returned per query
DEFAULT_LIMIT = 200

# ripgrep binary — use the one bundled with Claude Code or system rg
_RG = "rg"


def _rg_available() -> bool:
    try:
        subprocess.run([_RG, "--version"], capture_output=True, check=True, timeout=5)
        return True
    except Exception:
        return False


# ── Full-text search ──────────────────────────────────────────────────────────

def search_text(
    query: str,
    root_dirs: List[Path],
    language: Optional[str] = None,
    case_sensitive: bool = False,
    max_results: int = DEFAULT_LIMIT,
) -> List[Dict[str, Any]]:
    """
    Run ripgrep and return structured results.
    Each result: {file, line, column, text, language}
    Label: BEST-EFFORT — searches live filesystem (may differ from index).
    """
    if not _rg_available():
        return _fallback_search(query, root_dirs, language, case_sensitive, max_results)

    cmd = [_RG, "--json", "--max-count", str(max_results)]
    if not case_sensitive:
        cmd.append("--ignore-case")
    if language:
        exts = _lang_to_globs(language)
        for ext in exts:
            cmd += ["--glob", ext]

    cmd.append(query)
    cmd += [str(d) for d in root_dirs if d.exists()]

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return _parse_rg_json(proc.stdout, max_results)
    except subprocess.TimeoutExpired:
        return []
    except Exception:
        return []


def _parse_rg_json(output: str, max_results: int) -> List[Dict[str, Any]]:
    results = []
    for line in output.splitlines():
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if obj.get("type") != "match":
            continue
        data = obj["data"]
        path = data["path"]["text"]
        line_no = data["line_number"]
        for sub in data.get("submatches", []):
            results.append({
                "file": path,
                "line": line_no,
                "column": sub["start"] + 1,
                "text": data["lines"]["text"].rstrip("\n"),
                "language": _ext_to_lang(Path(path).suffix),
            })
        if len(results) >= max_results:
            break
    return results[:max_results]


def _fallback_search(
    query: str,
    root_dirs: List[Path],
    language: Optional[str],
    case_sensitive: bool,
    max_results: int,
) -> List[Dict[str, Any]]:
    """Pure-Python grep fallback when ripgrep is unavailable."""
    import re
    flags = 0 if case_sensitive else re.IGNORECASE
    try:
        pattern = re.compile(query, flags)
    except re.error:
        pattern = re.compile(re.escape(query), flags)

    results = []
    from .parsers import detect_language, SKIP_DIRS
    for root in root_dirs:
        for p in sorted(root.rglob("*")):
            if p.is_dir() or any(part in SKIP_DIRS for part in p.parts):
                continue
            lang = detect_language(p)
            if lang is None:
                continue
            if language and lang != language:
                continue
            try:
                for i, line in enumerate(p.read_text(errors="replace").splitlines(), 1):
                    if pattern.search(line):
                        results.append({"file": str(p), "line": i, "column": 1,
                                        "text": line.rstrip(), "language": lang})
                        if len(results) >= max_results:
                            return results
            except OSError:
                pass
    return results


# ── Symbol queries ────────────────────────────────────────────────────────────

def find_symbol(
    name: str,
    language: Optional[str] = None,
    kind: Optional[str] = None,
    db_path: Path = DB_PATH,
    limit: int = DEFAULT_LIMIT,
) -> List[Dict[str, Any]]:
    """
    Find symbol definitions by name. Returns candidate list with full scope tuple.
    Label: BEST-EFFORT SYNTACTIC — tree-sitter parse; no type resolution.
    """
    conn = get_connection(db_path)
    sql = """
        SELECT s.name, s.kind, s.line_start, s.line_end, s.signature, s.language,
               f.path
        FROM symbols s JOIN files f ON s.file_id = f.id
        WHERE s.name LIKE ?
        AND s.kind IN ('function','method','class','interface','type','variable','table','column','selector')
    """
    params: List[Any] = [f"%{name}%"]
    if language:
        sql += " AND s.language = ?"
        params.append(language)
    if kind:
        sql += " AND s.kind = ?"
        params.append(kind)
    sql += " ORDER BY f.path LIMIT ?"
    params.append(limit)

    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def find_usages(
    name: str,
    root_dirs: List[Path],
    language: Optional[str] = None,
    max_results: int = DEFAULT_LIMIT,
) -> List[Dict[str, Any]]:
    """
    Find all textual occurrences of a name (best-effort syntactic; not semantic).
    Uses ripgrep with word-boundary pattern.
    """
    return search_text(
        rf"\b{name}\b",
        root_dirs,
        language=language,
        case_sensitive=True,
        max_results=max_results,
    )


def find_imports(
    module: str,
    db_path: Path = DB_PATH,
    limit: int = DEFAULT_LIMIT,
) -> List[Dict[str, Any]]:
    """Find all files that import a given module name."""
    conn = get_connection(db_path)
    rows = conn.execute(
        """
        SELECT i.module, i.alias, i.line, f.path, f.language
        FROM imports i JOIN files f ON i.file_id = f.id
        WHERE i.module LIKE ?
        ORDER BY f.path LIMIT ?
        """,
        (f"%{module}%", limit),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_dependencies(
    file_path: str,
    db_path: Path = DB_PATH,
) -> List[Dict[str, Any]]:
    """List all imports for a given file path."""
    conn = get_connection(db_path)
    rows = conn.execute(
        """
        SELECT i.module, i.alias, i.line
        FROM imports i JOIN files f ON i.file_id = f.id
        WHERE f.path = ?
        ORDER BY i.line
        """,
        (file_path,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def list_files(
    language: Optional[str] = None,
    db_path: Path = DB_PATH,
    limit: int = 5000,
) -> List[Dict[str, Any]]:
    """List indexed files, optionally filtered by language."""
    conn = get_connection(db_path)
    sql = "SELECT path, language, size_bytes, line_count, sha256, indexed_at FROM files"
    params: List[Any] = []
    if language:
        sql += " WHERE language = ?"
        params.append(language)
    sql += " ORDER BY path LIMIT ?"
    params.append(limit)
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def search_docs(
    query: str,
    db_path: Path = DB_PATH,
    fmt: Optional[str] = None,
    limit: int = DEFAULT_LIMIT,
) -> List[Dict[str, Any]]:
    """
    Full-text search across document chunks (PDF, Word, HTML, text).
    Each result: {file, fmt, title, section, page, body, chunk_index}
    """
    conn = get_connection(db_path)
    sql = """
        SELECT f.path, f.language AS fmt,
               c.title, c.section, c.page, c.body, c.chunk_index
        FROM chunks c JOIN files f ON c.file_id = f.id
        WHERE (c.body LIKE ? OR c.title LIKE ?)
    """
    pattern = f"%{query}%"
    params: List[Any] = [pattern, pattern]
    if fmt:
        sql += " AND f.language = ?"
        params.append(fmt)
    sql += " ORDER BY f.path, c.chunk_index LIMIT ?"
    params.append(limit)
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_stats(db_path: Path = DB_PATH) -> Dict[str, Any]:
    """Return index statistics."""
    conn = get_connection(db_path)
    file_count   = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    symbol_count = conn.execute("SELECT COUNT(*) FROM symbols").fetchone()[0]
    import_count = conn.execute("SELECT COUNT(*) FROM imports").fetchone()[0]
    chunk_count  = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
    langs = conn.execute(
        "SELECT language, COUNT(*) as cnt FROM files GROUP BY language ORDER BY cnt DESC"
    ).fetchall()
    conn.close()
    return {
        "files":     file_count,
        "symbols":   symbol_count,
        "imports":   import_count,
        "chunks":    chunk_count,
        "languages": {r["language"]: r["cnt"] for r in langs},
    }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _lang_to_globs(language: str) -> List[str]:
    mapping = {
        "python":     ["*.py"],
        "typescript": ["*.ts", "*.tsx"],
        "tsx":        ["*.tsx"],
        "javascript": ["*.js", "*.jsx", "*.mjs"],
        "sql":        ["*.sql"],
        "shell":      ["*.sh", "*.bash", "*.zsh"],
        "html":       ["*.html", "*.htm"],
        "css":        ["*.css", "*.scss"],
        "yaml":       ["*.yaml", "*.yml"],
        "json":       ["*.json"],
        "markdown":   ["*.md", "*.rst"],
        "graphql":    ["*.graphql", "*.gql"],
        "proto":      ["*.proto"],
        "notebook":   ["*.ipynb"],
    }
    return mapping.get(language, [f"*.{language}"])


def _ext_to_lang(ext: str) -> str:
    from .parsers import EXTENSION_MAP
    return EXTENSION_MAP.get(ext.lower(), "unknown")
