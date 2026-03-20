"""Language detection and parser dispatch."""

from pathlib import Path
from typing import List, Dict, Any, Optional

# Map file extension → (language_name, parser_module)
EXTENSION_MAP: Dict[str, str] = {
    # Code — full AST
    ".py":      "python",
    ".ts":      "typescript",
    ".tsx":     "tsx",
    ".js":      "javascript",
    ".jsx":     "javascript",
    ".mjs":     "javascript",
    ".cjs":     "javascript",
    ".sql":     "sql",
    ".sh":      "shell",
    ".bash":    "shell",
    ".zsh":     "shell",
    ".html":    "html",
    ".htm":     "html",
    ".css":     "css",
    ".scss":    "css",
    # Notebooks
    ".ipynb":   "notebook",
    # Generic regex-based
    ".yaml":    "yaml",
    ".yml":     "yaml",
    ".json":    "json",
    ".md":      "markdown",
    ".rst":     "markdown",
    ".graphql": "graphql",
    ".gql":     "graphql",
    ".proto":   "proto",
    # C / C++
    ".c":       "c",
    ".h":       "c",
    ".cpp":     "cpp",
    ".cc":      "cpp",
    ".cxx":     "cpp",
    ".hpp":     "cpp",
    ".hxx":     "cpp",
    ".hh":      "cpp",
    # Domain / simulation files
    ".data":    "domain",
    ".inc":     "domain",
    ".DATA":    "domain",
    # Assets — metadata only
    ".csv":     "csv",
    ".svg":     "text",
    ".txt":     "text",
}

SKIP_DIRS = {
    ".git", "__pycache__", "node_modules", ".venv", "venv", ".env",
    "dist", "build", ".next", ".nuxt", "coverage", ".mypy_cache",
    ".pytest_cache", ".tox", "eggs", ".eggs",
}


def detect_language(path: Path) -> Optional[str]:
    """Return language name for a file path, or None to skip."""
    if path.name.startswith("."):
        return None
    return EXTENSION_MAP.get(path.suffix.lower())


def parse_file(path: Path, language: str) -> List[Dict[str, Any]]:
    """
    Parse a source file and return a list of symbol dicts.

    Each symbol dict has keys:
        name, kind, line_start, line_end, signature, imports (list of {module, alias, line})
    Returns [] on any parse error (best-effort, never raises).
    """
    try:
        text = path.read_bytes()
    except (OSError, PermissionError):
        return []

    try:
        if language == "python":
            from .python import parse
        elif language in ("typescript", "tsx"):
            from .typescript import parse
        elif language == "javascript":
            from .javascript import parse
        elif language == "notebook":
            from .notebook import parse
        elif language in ("c", "cpp"):
            from .c import parse
        elif language in ("yaml", "json", "markdown", "graphql", "proto", "domain", "csv", "text"):
            from .generic import parse
        elif language in ("sql", "shell", "html", "css"):
            from .generic import parse
        else:
            return []

        return parse(text, language)
    except Exception:
        return []
