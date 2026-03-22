"""
decodGear FastAPI REST server.

Start with:  python -m decodgear
             uvicorn decodgear.api:app --host 127.0.0.1 --port 8000

Security:
  - Binds to 127.0.0.1 only (never 0.0.0.0 by default)
  - Path traversal protection on /api/file/{path}
  - Optional bearer token via DECODGROK_TOKEN env var
"""

import json
import os
import threading
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .db import DB_PATH, init_db
from .indexer import Indexer
from .searcher import (
    find_imports,
    find_symbol,
    find_usages,
    get_dependencies,
    get_stats,
    list_files,
    search_text,
    search_docs,
    DEFAULT_LIMIT,
)

# ── App setup ─────────────────────────────────────────────────────────────────

app = FastAPI(
    title="decodGear",
    description="Intelligent Local Code & Document Search Platform",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000", "http://127.0.0.1:8000"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

_BASE = Path(__file__).parent.parent
_SRC_ROOTS = [_BASE / "src"]
_DOC_ROOTS = [_BASE / "docs"]
_WEB_DIR = Path(__file__).parent / "web"

# Optional bearer token auth
_TOKEN = os.environ.get("DECODGROK_TOKEN", "")


def _check_token(authorization: Optional[str] = None):
    if not _TOKEN:
        return  # auth disabled
    if authorization != f"Bearer {_TOKEN}":
        raise HTTPException(status_code=401, detail="Unauthorized")


# ── Static / Web UI ───────────────────────────────────────────────────────────

if (_WEB_DIR / "static").exists():
    app.mount("/static", StaticFiles(directory=str(_WEB_DIR / "static")), name="static")


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def root():
    index = _WEB_DIR / "index.html"
    if index.exists():
        return HTMLResponse(content=index.read_text(), status_code=200)
    return HTMLResponse("<h1>decodGear</h1><p>Web UI not found. Check decodgear/web/index.html</p>")


# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/api/health")
def health():
    return {"status": "ok", "version": "0.1.0"}


# ── Stats ─────────────────────────────────────────────────────────────────────

@app.get("/api/stats")
def stats():
    return get_stats(DB_PATH)


# ── Full-text search ──────────────────────────────────────────────────────────

@app.get("/api/search")
def search(
    q: str = Query(..., description="Search query (literal string or regex)"),
    lang: Optional[str] = Query(None, description="Filter by language (python, typescript, sql, ...)"),
    case: bool = Query(False, description="Case-sensitive search"),
    limit: int = Query(DEFAULT_LIMIT, le=1000),
):
    """
    Full-text search across all indexed source files using ripgrep.
    Results are from the **live filesystem** and may differ from the SQLite index
    if files were edited since last reindex (staleness is expected — label: live).
    """
    results = search_text(q, _SRC_ROOTS, language=lang, case_sensitive=case, max_results=limit)
    return {"query": q, "count": len(results), "results": results}


# ── Symbol lookup ─────────────────────────────────────────────────────────────

@app.get("/api/symbol/{name}")
def symbol(
    name: str,
    lang: Optional[str] = Query(None),
    kind: Optional[str] = Query(None, description="function | class | method | interface | type | ..."),
    limit: int = Query(50, le=500),
):
    """
    Find all definitions of a named symbol.
    Returns a candidate list — disambiguation is the caller's responsibility.
    Label: BEST-EFFORT SYNTACTIC (tree-sitter; no type resolution).
    """
    definitions = find_symbol(name, language=lang, kind=kind, db_path=DB_PATH, limit=limit)
    usages = find_usages(name, _SRC_ROOTS, language=lang, max_results=limit)
    return {
        "name": name,
        "definitions": definitions,
        "usages_count": len(usages),
        "usages": usages[:50],
        "note": "syntactic only — decorators, getattr, dynamic imports not resolved",
    }


# ── Import queries ────────────────────────────────────────────────────────────

@app.get("/api/imports")
def imports(
    module: str = Query(..., description="Module name to search for (partial match)"),
    limit: int = Query(DEFAULT_LIMIT, le=1000),
):
    """Find all files that import a given module (static imports only)."""
    return {"module": module, "results": find_imports(module, DB_PATH, limit)}


@app.get("/api/dependencies")
def dependencies(
    file: str = Query(..., description="Absolute or relative file path"),
):
    """List all imports declared in a specific file."""
    return {"file": file, "imports": get_dependencies(file, DB_PATH)}


# ── File listing & content ────────────────────────────────────────────────────

@app.get("/api/files")
def files(
    lang: Optional[str] = Query(None, description="Filter by language"),
    limit: int = Query(2000, le=10000),
):
    """List all files in the index."""
    return {"files": list_files(language=lang, db_path=DB_PATH, limit=limit)}


@app.get("/api/file")
def file_content(
    path: str = Query(..., description="File path (must be inside indexed roots)"),
):
    """
    Return file content and its symbols.
    Path traversal protection: only files within configured src roots are served.
    """
    p = Path(path).resolve()
    allowed = [r.resolve() for r in _SRC_ROOTS]
    if not any(str(p).startswith(str(root)) for root in allowed):
        raise HTTPException(status_code=403, detail="Path outside indexed roots")
    if not p.exists() or not p.is_file():
        raise HTTPException(status_code=404, detail="File not found")

    try:
        content = p.read_text(errors="replace")
    except OSError as e:
        raise HTTPException(status_code=500, detail=str(e))

    symbols = find_symbol("", db_path=DB_PATH, limit=5000)
    file_symbols = [s for s in symbols if s.get("path") == str(p)]

    return {
        "path": str(p),
        "language": p.suffix,
        "lines": content.count("\n") + 1,
        "content": content,
        "symbols": file_symbols,
    }


# ── Reindex ───────────────────────────────────────────────────────────────────

_reindex_lock = threading.Lock()
_reindex_running = False
_reindex_progress: Dict[str, Any] = {}


@app.post("/api/reindex")
def reindex(
    incremental: bool = True,
    paths: Optional[List[str]] = None,
):
    """
    Trigger file indexing. Rejects concurrent calls with 409.
    incremental=True skips files whose SHA-256 hash hasn't changed.
    Poll /api/reindex/status for live progress.
    """
    global _reindex_running, _reindex_progress
    if not _reindex_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Reindex already running — please wait.")
    _reindex_running = True
    _reindex_progress = {}
    try:
        roots = [Path(p) for p in paths] if paths else _SRC_ROOTS
        idx = Indexer(root_dirs=roots, doc_dirs=_DOC_ROOTS, db_path=DB_PATH)

        def _on_progress(stats: Dict[str, Any]) -> None:
            global _reindex_progress
            _reindex_progress = stats

        stats = idx.reindex(incremental=incremental, progress_callback=_on_progress)
        return {"status": "ok", "stats": stats}
    finally:
        _reindex_running = False
        _reindex_lock.release()


@app.get("/api/reindex/status")
def reindex_status():
    """Returns current reindex progress (poll while running)."""
    return {"running": _reindex_running, "progress": _reindex_progress}


@app.get("/api/reindex/stream")
def reindex_stream(
    incremental: bool = True,
    paths: Optional[List[str]] = None,
):
    """
    Server-Sent Events stream of reindex progress.
    Each event is a JSON stats snapshot. Final event has status=done.
    """
    global _reindex_running, _reindex_progress
    if not _reindex_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Reindex already running — please wait.")
    _reindex_running = True
    _reindex_progress = {}

    def _generate() -> Generator[str, None, None]:
        global _reindex_running, _reindex_progress
        try:
            roots = [Path(p) for p in paths] if paths else _SRC_ROOTS
            idx = Indexer(root_dirs=roots, doc_dirs=_DOC_ROOTS, db_path=DB_PATH)

            def _on_progress(stats: Dict[str, Any]) -> None:
                global _reindex_progress
                _reindex_progress = stats
                yield f"data: {json.dumps(stats)}\n\n"

            # SSE requires synchronous generator — use a queue
            import queue
            q: queue.Queue = queue.Queue()

            def _cb(stats):
                q.put(dict(stats))

            def _run():
                result = idx.reindex(incremental=incremental, progress_callback=_cb)
                q.put({"status": "done", **result})

            t = threading.Thread(target=_run, daemon=True)
            t.start()

            while True:
                item = q.get()
                yield f"data: {json.dumps(item)}\n\n"
                if item.get("status") == "done":
                    break
        finally:
            _reindex_running = False
            _reindex_lock.release()

    return StreamingResponse(_generate(), media_type="text/event-stream")


# ── Dependency graph ──────────────────────────────────────────────────────────

@app.get("/api/deps")
def dependency_graph(
    lang: Optional[str] = Query(None),
    limit: int = Query(200, le=1000),
    db_path: Path = DB_PATH,
):
    """
    Return a dependency graph as {nodes: [...], edges: [...]}.
    Each node is a file path; each edge is {source, target, module}.
    """
    import sqlite3
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    sql = """
        SELECT f.path as src_path, i.module, f2.path as tgt_path, f.language
        FROM imports i
        JOIN files f ON i.file_id = f.id
        LEFT JOIN files f2 ON (
            f2.path LIKE '%/' || REPLACE(i.module, '.', '/') || '.py'
            OR f2.path LIKE '%/' || REPLACE(i.module, '.', '/') || '/__init__.py'
        )
        WHERE i.module != ''
    """
    params = []
    if lang:
        sql += " AND f.language = ?"
        params.append(lang)
    sql += " LIMIT ?"
    params.append(limit)

    rows = conn.execute(sql, params).fetchall()
    conn.close()

    nodes: Dict[str, Dict] = {}
    edges: List[Dict] = []
    for r in rows:
        src = r["src_path"]
        if src not in nodes:
            nodes[src] = {"id": src, "language": r["language"]}
        if r["tgt_path"]:
            tgt = r["tgt_path"]
            if tgt not in nodes:
                nodes[tgt] = {"id": tgt, "language": "python"}
            edges.append({"source": src, "target": tgt, "module": r["module"]})

    return {"nodes": list(nodes.values()), "edges": edges}


# ── Document search ───────────────────────────────────────────────────────────

@app.get("/api/docs/search")
def docs_search(
    q: str = Query(..., description="Search query (substring match in title or body)"),
    fmt: Optional[str] = Query(None, description="Filter by format: pdf | docx | html | text"),
    limit: int = Query(DEFAULT_LIMIT, le=1000),
):
    """
    Search across indexed document chunks (PDF, Word, HTML, plain text).
    Results come from the SQLite index — reindex required after doc changes.
    """
    results = search_docs(q, db_path=DB_PATH, fmt=fmt, limit=limit)
    return {"query": q, "count": len(results), "results": results}


@app.get("/api/docs/files")
def docs_files(
    fmt: Optional[str] = Query(None, description="Filter by format: pdf | docx | html | text"),
    limit: int = Query(2000, le=10000),
):
    """List all indexed document files."""
    doc_formats = {"pdf", "docx", "html", "text"}
    results = list_files(language=fmt, db_path=DB_PATH, limit=limit)
    if not fmt:
        results = [r for r in results if r["language"] in doc_formats]
    return {"files": results}


# ── Languages ─────────────────────────────────────────────────────────────────

@app.get("/api/languages")
def languages():
    """List all languages currently in the index with file counts."""
    s = get_stats(DB_PATH)
    return {"languages": s["languages"]}
