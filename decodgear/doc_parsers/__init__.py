"""
decodGear Document Parsers — dispatch for PDF, Word, HTML, plain text.

Each parser returns a list of chunk dicts:
    {
        "title":   str,    # section heading or filename
        "body":    str,    # paragraph / chunk text
        "page":    int,    # page number (PDFs) or 0
        "section": str,    # nearest heading (best-effort)
    }
"""

from pathlib import Path
from typing import List, Dict, Any, Optional

# Supported doc extensions → format label
DOC_EXTENSION_MAP: Dict[str, str] = {
    ".pdf":  "pdf",
    ".docx": "docx",
    ".doc":  "docx",
    ".html": "html",
    ".htm":  "html",
    ".txt":  "text",
    ".rst":  "text",
}

DOC_SKIP_DIRS = {
    ".git", "__pycache__", "node_modules", ".venv", "venv",
    ".tox", "dist", "build", ".mypy_cache",
}


def detect_doc_format(path: Path) -> Optional[str]:
    return DOC_EXTENSION_MAP.get(path.suffix.lower())


def parse_doc(path: Path, fmt: str) -> List[Dict[str, Any]]:
    """Dispatch to the correct parser. Returns list of chunk dicts."""
    try:
        if fmt == "pdf":
            from .pdf import parse_pdf
            return parse_pdf(path)
        elif fmt == "docx":
            from .docx import parse_docx
            return parse_docx(path)
        elif fmt == "html":
            from .html import parse_html
            return parse_html(path)
        elif fmt == "text":
            from .text import parse_text
            return parse_text(path)
    except Exception:
        pass
    return []
