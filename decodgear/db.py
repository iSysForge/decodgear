"""SQLite schema initialisation and connection helpers."""

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data" / "index.db"

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS schema_version (
    version     INTEGER PRIMARY KEY,
    applied_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

-- One row per indexed file
CREATE TABLE IF NOT EXISTS files (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    path            TEXT    NOT NULL UNIQUE,
    language        TEXT    NOT NULL,
    size_bytes      INTEGER NOT NULL DEFAULT 0,
    line_count      INTEGER NOT NULL DEFAULT 0,
    sha256          TEXT    NOT NULL DEFAULT '',
    indexed_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- One row per named symbol (function, class, method, type, variable...)
CREATE TABLE IF NOT EXISTS symbols (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id     INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    name        TEXT    NOT NULL,
    kind        TEXT    NOT NULL,   -- function | class | method | import | variable | heading | key | field | type
    line_start  INTEGER NOT NULL,
    line_end    INTEGER NOT NULL DEFAULT 0,
    signature   TEXT    NOT NULL DEFAULT '',
    language    TEXT    NOT NULL DEFAULT ''
);

-- Imports / dependencies (from X import Y  /  import X  /  require('X'))
CREATE TABLE IF NOT EXISTS imports (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id     INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    module      TEXT    NOT NULL,
    alias       TEXT    NOT NULL DEFAULT '',
    line        INTEGER NOT NULL DEFAULT 0
);

-- Document chunks (Step 2): paragraphs/sections from PDF, Word, HTML, text
CREATE TABLE IF NOT EXISTS chunks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id     INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    title       TEXT    NOT NULL DEFAULT '',
    body        TEXT    NOT NULL DEFAULT '',
    page        INTEGER NOT NULL DEFAULT 0,
    section     TEXT    NOT NULL DEFAULT '',
    chunk_index INTEGER NOT NULL DEFAULT 0,
    indexed_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_symbols_name     ON symbols(name);
CREATE INDEX IF NOT EXISTS idx_symbols_file     ON symbols(file_id);
CREATE INDEX IF NOT EXISTS idx_symbols_kind     ON symbols(kind);
CREATE INDEX IF NOT EXISTS idx_symbols_lang     ON symbols(language);
CREATE INDEX IF NOT EXISTS idx_imports_module   ON imports(module);
CREATE INDEX IF NOT EXISTS idx_imports_file     ON imports(file_id);
CREATE INDEX IF NOT EXISTS idx_files_language   ON files(language);
CREATE INDEX IF NOT EXISTS idx_files_path       ON files(path);
CREATE INDEX IF NOT EXISTS idx_chunks_file      ON chunks(file_id);
CREATE INDEX IF NOT EXISTS idx_chunks_title     ON chunks(title);
"""

CURRENT_VERSION = 2

# Applied incrementally on existing databases
MIGRATIONS = {
    2: """
    CREATE TABLE IF NOT EXISTS chunks (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        file_id     INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
        title       TEXT    NOT NULL DEFAULT '',
        body        TEXT    NOT NULL DEFAULT '',
        page        INTEGER NOT NULL DEFAULT 0,
        section     TEXT    NOT NULL DEFAULT '',
        chunk_index INTEGER NOT NULL DEFAULT 0,
        indexed_at  TEXT    NOT NULL DEFAULT (datetime('now'))
    );
    CREATE INDEX IF NOT EXISTS idx_chunks_file  ON chunks(file_id);
    CREATE INDEX IF NOT EXISTS idx_chunks_title ON chunks(title);
    """,
}


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """Create schema, run pending migrations, return an open connection."""
    conn = get_connection(db_path)
    conn.executescript(SCHEMA)

    row = conn.execute(
        "SELECT MAX(version) AS v FROM schema_version"
    ).fetchone()
    current = row["v"] if row and row["v"] else 0

    if current == 0:
        conn.execute("INSERT INTO schema_version(version) VALUES (?)", (CURRENT_VERSION,))
        conn.commit()
    else:
        for ver in sorted(MIGRATIONS):
            if ver > current:
                conn.executescript(MIGRATIONS[ver])
                conn.execute("INSERT INTO schema_version(version) VALUES (?)", (ver,))
                conn.commit()

    return conn
