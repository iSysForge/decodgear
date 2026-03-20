"""
Generic regex-based parser for: YAML, JSON, Markdown, GraphQL, Protobuf,
domain/simulation files (.data, .inc), SQL, Shell, HTML, CSS, CSV, plain text.

All parsers are best-effort — they extract named symbols via regex patterns.
Accuracy label: syntactic / pattern-based (not semantic).
"""

import re
from typing import List, Dict, Any


# ── YAML ─────────────────────────────────────────────────────────────────────
_YAML_KEY = re.compile(r"^(\s*)(\w[\w\-\.]*)\s*:", re.MULTILINE)


def _parse_yaml(text: str) -> List[Dict]:
    symbols = []
    for m in _YAML_KEY.finditer(text):
        indent = len(m.group(1))
        kind = "key" if indent > 0 else "top_key"
        symbols.append({"name": m.group(2), "kind": kind,
                         "line_start": text[:m.start()].count("\n") + 1,
                         "line_end": text[:m.start()].count("\n") + 1, "signature": m.group(0).strip()})
    return symbols


# ── JSON ──────────────────────────────────────────────────────────────────────
_JSON_KEY = re.compile(r'"(\w[\w\-\.]*)":\s*', re.MULTILINE)


def _parse_json(text: str) -> List[Dict]:
    symbols = []
    for m in _JSON_KEY.finditer(text):
        symbols.append({"name": m.group(1), "kind": "key",
                         "line_start": text[:m.start()].count("\n") + 1,
                         "line_end": text[:m.start()].count("\n") + 1, "signature": m.group(0).strip()})
    return symbols


# ── Markdown / RST ────────────────────────────────────────────────────────────
_MD_HEADING = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)
_RST_HEADING_UNDER = re.compile(r"^([^\n]+)\n([=\-~^\"'`#*+<>]{3,})\s*$", re.MULTILINE)


def _parse_markdown(text: str) -> List[Dict]:
    symbols = []
    for m in _MD_HEADING.finditer(text):
        level = len(m.group(1))
        symbols.append({"name": m.group(2).strip(), "kind": f"heading{level}",
                         "line_start": text[:m.start()].count("\n") + 1,
                         "line_end": text[:m.start()].count("\n") + 1, "signature": m.group(0).strip()})
    for m in _RST_HEADING_UNDER.finditer(text):
        symbols.append({"name": m.group(1).strip(), "kind": "heading",
                         "line_start": text[:m.start()].count("\n") + 1,
                         "line_end": text[:m.start()].count("\n") + 1, "signature": m.group(0).strip()[:80]})
    return symbols


# ── GraphQL ───────────────────────────────────────────────────────────────────
_GQL_TYPE  = re.compile(r"^(type|interface|enum|input|union|scalar)\s+(\w+)", re.MULTILINE)
_GQL_QUERY = re.compile(r"^(query|mutation|subscription)\s+(\w+)", re.MULTILINE)


def _parse_graphql(text: str) -> List[Dict]:
    symbols = []
    for m in _GQL_TYPE.finditer(text):
        symbols.append({"name": m.group(2), "kind": m.group(1),
                         "line_start": text[:m.start()].count("\n") + 1,
                         "line_end": text[:m.start()].count("\n") + 1, "signature": m.group(0)})
    for m in _GQL_QUERY.finditer(text):
        symbols.append({"name": m.group(2), "kind": m.group(1),
                         "line_start": text[:m.start()].count("\n") + 1,
                         "line_end": text[:m.start()].count("\n") + 1, "signature": m.group(0)})
    return symbols


# ── Protobuf ──────────────────────────────────────────────────────────────────
_PROTO_MSG  = re.compile(r"^message\s+(\w+)\s*\{", re.MULTILINE)
_PROTO_SVC  = re.compile(r"^service\s+(\w+)\s*\{", re.MULTILINE)
_PROTO_RPC  = re.compile(r"^\s+rpc\s+(\w+)\s*\(", re.MULTILINE)
_PROTO_ENUM = re.compile(r"^enum\s+(\w+)\s*\{", re.MULTILINE)
_PROTO_FIELD = re.compile(r"^\s+(?:optional|required|repeated)?\s+\w+\s+(\w+)\s*=\s*\d+", re.MULTILINE)


def _parse_proto(text: str) -> List[Dict]:
    symbols = []
    for pat, kind in [(_PROTO_MSG, "message"), (_PROTO_SVC, "service"),
                       (_PROTO_RPC, "rpc"), (_PROTO_ENUM, "enum")]:
        for m in pat.finditer(text):
            symbols.append({"name": m.group(1), "kind": kind,
                             "line_start": text[:m.start()].count("\n") + 1,
                             "line_end": text[:m.start()].count("\n") + 1, "signature": m.group(0).strip()})
    return symbols


# ── Domain / simulation files (.data, .inc, proto-txt) ───────────────────────
_DOMAIN_KEY  = re.compile(r"^(\s*)(\w[\w\-\./]*)\s+", re.MULTILINE)
_DOMAIN_SEC  = re.compile(r"^\s*/(\w+)\s*$", re.MULTILINE)


def _parse_domain(text: str) -> List[Dict]:
    symbols = []
    for m in _DOMAIN_SEC.finditer(text):
        symbols.append({"name": m.group(1), "kind": "section",
                         "line_start": text[:m.start()].count("\n") + 1,
                         "line_end": text[:m.start()].count("\n") + 1, "signature": m.group(0).strip()})
    seen = set()
    for m in _DOMAIN_KEY.finditer(text):
        name = m.group(2)
        if name not in seen and not name.startswith("--"):
            seen.add(name)
            symbols.append({"name": name, "kind": "parameter",
                             "line_start": text[:m.start()].count("\n") + 1,
                             "line_end": text[:m.start()].count("\n") + 1, "signature": m.group(0).strip()[:80]})
    return symbols


# ── SQL ───────────────────────────────────────────────────────────────────────
_SQL_CREATE = re.compile(
    r"CREATE\s+(?:OR\s+REPLACE\s+)?(?:TABLE|VIEW|PROCEDURE|FUNCTION|INDEX|TRIGGER)\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)",
    re.IGNORECASE | re.MULTILINE)


def _parse_sql(text: str) -> List[Dict]:
    symbols = []
    for m in _SQL_CREATE.finditer(text):
        kind = m.group(0).split()[1].lower().replace("replace", "view")
        if "table" in kind.lower():
            kind = "table"
        elif "view" in kind.lower():
            kind = "view"
        elif "procedure" in kind.lower():
            kind = "procedure"
        elif "function" in kind.lower():
            kind = "function"
        symbols.append({"name": m.group(1), "kind": kind,
                         "line_start": text[:m.start()].count("\n") + 1,
                         "line_end": text[:m.start()].count("\n") + 1, "signature": m.group(0)[:120]})
    return symbols


# ── Shell ─────────────────────────────────────────────────────────────────────
_SH_FUNC = re.compile(r"^(?:function\s+)?(\w+)\s*\(\s*\)\s*\{", re.MULTILINE)
_SH_SOURCE = re.compile(r"^\s*(?:\.|source)\s+([\w./\-]+)", re.MULTILINE)


def _parse_shell(text: str) -> List[Dict]:
    symbols = []
    imports = []
    for m in _SH_FUNC.finditer(text):
        symbols.append({"name": m.group(1), "kind": "function",
                         "line_start": text[:m.start()].count("\n") + 1,
                         "line_end": text[:m.start()].count("\n") + 1, "signature": m.group(0).strip()})
    for m in _SH_SOURCE.finditer(text):
        imports.append({"module": m.group(1), "alias": "", "line": text[:m.start()].count("\n") + 1})
    return [{"symbols": symbols, "imports": imports}]


# ── HTML ──────────────────────────────────────────────────────────────────────
_HTML_ID    = re.compile(r'id=["\'](\w[\w\-]*)["\']', re.IGNORECASE)
_HTML_CLASS = re.compile(r'class=["\']([^"\']+)["\']', re.IGNORECASE)
_HTML_H     = re.compile(r"<(h[1-6])[^>]*>(.*?)</\1>", re.IGNORECASE | re.DOTALL)


def _parse_html(text: str) -> List[Dict]:
    symbols = []
    for m in _HTML_ID.finditer(text):
        symbols.append({"name": m.group(1), "kind": "id",
                         "line_start": text[:m.start()].count("\n") + 1,
                         "line_end": text[:m.start()].count("\n") + 1, "signature": m.group(0)})
    for m in _HTML_H.finditer(text):
        heading_text = re.sub(r"<[^>]+>", "", m.group(2)).strip()[:80]
        symbols.append({"name": heading_text, "kind": m.group(1),
                         "line_start": text[:m.start()].count("\n") + 1,
                         "line_end": text[:m.start()].count("\n") + 1, "signature": heading_text})
    return symbols


# ── CSS / SCSS ────────────────────────────────────────────────────────────────
_CSS_SELECTOR = re.compile(r"^([.#][\w\-]+)\s*(?:,|\{)", re.MULTILINE)
_CSS_VAR      = re.compile(r"(--[\w\-]+)\s*:", re.MULTILINE)


def _parse_css(text: str) -> List[Dict]:
    symbols = []
    for m in _CSS_SELECTOR.finditer(text):
        kind = "class" if m.group(1).startswith(".") else "id"
        symbols.append({"name": m.group(1), "kind": kind,
                         "line_start": text[:m.start()].count("\n") + 1,
                         "line_end": text[:m.start()].count("\n") + 1, "signature": m.group(0).strip()})
    for m in _CSS_VAR.finditer(text):
        symbols.append({"name": m.group(1), "kind": "variable",
                         "line_start": text[:m.start()].count("\n") + 1,
                         "line_end": text[:m.start()].count("\n") + 1, "signature": m.group(0).strip()})
    return symbols


# ── CSV ───────────────────────────────────────────────────────────────────────
def _parse_csv(text: str) -> List[Dict]:
    first_line = text.split("\n")[0]
    headers = [h.strip().strip('"') for h in first_line.split(",")]
    return [{"name": h, "kind": "column", "line_start": 1, "line_end": 1, "signature": h}
            for h in headers if h]


# ── Dispatcher ────────────────────────────────────────────────────────────────
_PARSERS = {
    "yaml":     _parse_yaml,
    "json":     _parse_json,
    "markdown": _parse_markdown,
    "graphql":  _parse_graphql,
    "proto":    _parse_proto,
    "domain":   _parse_domain,
    "sql":      _parse_sql,
    "shell":    _parse_shell,
    "html":     _parse_html,
    "css":      _parse_css,
    "csv":      _parse_csv,
}


def parse(src: bytes, language: str) -> List[Dict[str, Any]]:
    text = src.decode("utf-8", errors="replace")
    fn = _PARSERS.get(language)
    if fn is None:
        return []
    result = fn(text)
    # Normalise: some parsers return list-of-dict, some return [{symbols, imports}]
    if result and isinstance(result[0], dict) and "symbols" in result[0]:
        return result
    symbols = [r for r in result if isinstance(r, dict) and "name" in r]
    return [{"symbols": symbols, "imports": []}]
