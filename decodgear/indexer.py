"""
decodGear Indexer — file walker, parser dispatch, SQLite writer.

Usage:
    from decodgear.indexer import Indexer
    idx = Indexer(root_dirs=[Path("src")], doc_dirs=[Path("docs")])
    stats = idx.reindex()
"""

import hashlib
import sqlite3
import time
from pathlib import Path
from typing import List, Dict, Any, Optional

from .db import init_db, DB_PATH
from .parsers import detect_language, parse_file, SKIP_DIRS
from .doc_parsers import detect_doc_format, parse_doc, DOC_SKIP_DIRS


class Indexer:
    def __init__(
        self,
        root_dirs: Optional[List[Path]] = None,
        doc_dirs: Optional[List[Path]] = None,
        db_path: Path = DB_PATH,
        ignore_file: Optional[Path] = None,
    ):
        base = Path(__file__).parent.parent
        self.root_dirs = root_dirs or [base / "src"]
        self.doc_dirs = doc_dirs or [base / "docs"]
        self.db_path = db_path
        self.ignore_patterns: List[str] = []

        # Load .decodgearignore
        ignore_path = ignore_file or (base / ".decodgearignore")
        if ignore_path.exists():
            for line in ignore_path.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#"):
                    self.ignore_patterns.append(line)

    # ── Public API ────────────────────────────────────────────────────────────

    def reindex(
        self,
        incremental: bool = True,
        progress_callback=None,
    ) -> Dict[str, Any]:
        """
        Walk root_dirs (code) and doc_dirs (documents), index changed files.
        Returns stats dict. progress_callback(stats) called every 50 files.
        """
        conn = init_db(self.db_path)
        t0 = time.time()
        stats = {
            "files_indexed": 0, "files_skipped": 0,
            "symbols_added": 0, "imports_added": 0,
            "chunks_added": 0, "errors": 0, "elapsed_s": 0.0,
        }

        # ── Code files ────────────────────────────────────────────────
        for root in self.root_dirs:
            if not root.exists():
                continue
            for path in self._walk(root, DOC_SKIP_DIRS | SKIP_DIRS):
                language = detect_language(path)
                if language is None:
                    stats["files_skipped"] += 1
                    continue
                try:
                    self._index_code_file(conn, path, language, incremental, stats)
                except Exception:
                    stats["errors"] += 1
                self._maybe_progress(stats, t0, progress_callback)

        # ── Document files ────────────────────────────────────────────
        for doc_root in self.doc_dirs:
            if not doc_root.exists():
                continue
            for path in self._walk(doc_root, DOC_SKIP_DIRS):
                fmt = detect_doc_format(path)
                if fmt is None:
                    stats["files_skipped"] += 1
                    continue
                try:
                    self._index_doc_file(conn, path, fmt, incremental, stats)
                except Exception:
                    stats["errors"] += 1
                self._maybe_progress(stats, t0, progress_callback)

        conn.commit()
        conn.close()
        stats["elapsed_s"] = round(time.time() - t0, 2)
        return stats

    def remove_file(self, path: Path) -> None:
        """Remove a single file from the index."""
        conn = init_db(self.db_path)
        conn.execute("DELETE FROM files WHERE path = ?", (str(path),))
        conn.commit()
        conn.close()

    # ── Internals ─────────────────────────────────────────────────────────────

    def _maybe_progress(self, stats, t0, callback):
        total = stats["files_indexed"] + stats["files_skipped"]
        if callback and total % 50 == 0:
            stats["elapsed_s"] = round(time.time() - t0, 2)
            callback(dict(stats))

    def _walk(self, root: Path, skip_dirs: set):
        for item in sorted(root.rglob("*")):
            if item.is_dir():
                continue
            if any(part in skip_dirs for part in item.parts):
                continue
            if self._is_ignored(item):
                continue
            yield item

    def _is_ignored(self, path: Path) -> bool:
        import fnmatch
        path_str = str(path)
        for pat in self.ignore_patterns:
            if fnmatch.fnmatch(path_str, pat) or fnmatch.fnmatch(path.name, pat):
                return True
        return False

    def _file_hash(self, path: Path) -> str:
        try:
            return hashlib.sha256(path.read_bytes()).hexdigest()[:16]
        except OSError:
            return ""

    def _upsert_file(
        self, conn, path_str, language, size_bytes, line_count, sha, incremental, stats
    ):
        """Upsert file row; return (file_id, is_new_or_changed)."""
        existing = conn.execute(
            "SELECT id, sha256 FROM files WHERE path = ?", (path_str,)
        ).fetchone()

        if incremental and existing and existing["sha256"] == sha:
            stats["files_skipped"] += 1
            return None, False

        if existing:
            conn.execute(
                "UPDATE files SET language=?, size_bytes=?, line_count=?, sha256=?, "
                "indexed_at=datetime('now') WHERE id=?",
                (language, size_bytes, line_count, sha, existing["id"]),
            )
            return existing["id"], True
        else:
            cur = conn.execute(
                "INSERT INTO files(path, language, size_bytes, line_count, sha256) "
                "VALUES (?,?,?,?,?)",
                (path_str, language, size_bytes, line_count, sha),
            )
            return cur.lastrowid, True

    def _index_code_file(
        self,
        conn: sqlite3.Connection,
        path: Path,
        language: str,
        incremental: bool,
        stats: Dict,
    ) -> None:
        sha = self._file_hash(path)
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
            line_count = content.count("\n") + 1
        except OSError:
            line_count = 0
        size_bytes = path.stat().st_size if path.exists() else 0

        file_id, changed = self._upsert_file(
            conn, str(path), language, size_bytes, line_count, sha, incremental, stats
        )
        if not changed:
            return

        conn.execute("DELETE FROM symbols WHERE file_id = ?", (file_id,))
        conn.execute("DELETE FROM imports WHERE file_id = ?", (file_id,))

        results = parse_file(path, language)
        for batch in results:
            symbols = batch.get("symbols", [])
            imports = batch.get("imports", [])
            conn.executemany(
                "INSERT INTO symbols(file_id, name, kind, line_start, line_end, signature, language) "
                "VALUES (?,?,?,?,?,?,?)",
                [(file_id, s["name"], s["kind"], s["line_start"],
                  s.get("line_end", s["line_start"]), s.get("signature", ""), language)
                 for s in symbols],
            )
            conn.executemany(
                "INSERT INTO imports(file_id, module, alias, line) VALUES (?,?,?,?)",
                [(file_id, i["module"], i.get("alias", ""), i.get("line", 0)) for i in imports],
            )
            stats["symbols_added"] += len(symbols)
            stats["imports_added"] += len(imports)

        stats["files_indexed"] += 1
        if stats["files_indexed"] % 100 == 0:
            conn.commit()

    def _index_doc_file(
        self,
        conn: sqlite3.Connection,
        path: Path,
        fmt: str,
        incremental: bool,
        stats: Dict,
    ) -> None:
        sha = self._file_hash(path)
        size_bytes = path.stat().st_size if path.exists() else 0

        file_id, changed = self._upsert_file(
            conn, str(path), fmt, size_bytes, 0, sha, incremental, stats
        )
        if not changed:
            return

        conn.execute("DELETE FROM chunks WHERE file_id = ?", (file_id,))

        chunks = parse_doc(path, fmt)
        conn.executemany(
            "INSERT INTO chunks(file_id, title, body, page, section, chunk_index) "
            "VALUES (?,?,?,?,?,?)",
            [(file_id, c["title"], c["body"], c.get("page", 0),
              c.get("section", ""), idx)
             for idx, c in enumerate(chunks)],
        )
        stats["chunks_added"] += len(chunks)
        stats["files_indexed"] += 1
        if stats["files_indexed"] % 100 == 0:
            conn.commit()
