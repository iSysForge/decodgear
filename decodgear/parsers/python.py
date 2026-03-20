"""Python parser using tree-sitter — extracts functions, classes, methods, imports."""

from typing import List, Dict, Any
import tree_sitter_python as tsp
from tree_sitter import Language, Parser, Node

_LANG = Language(tsp.language())
_PARSER = Parser(_LANG)

# Separate queries — def nodes only; name extracted directly from node field
_DEF_QUERY = _LANG.query("""
(function_definition) @func.def
(class_definition) @class.def
""")

_IMPORT_QUERY = _LANG.query("""
(import_statement
  name: (dotted_name) @import.name)

(import_from_statement
  module_name: (dotted_name)? @from.module
  name: (dotted_name) @from.name)

(import_from_statement
  module_name: (dotted_name)? @from.module2
  name: (aliased_import
    name: (dotted_name) @from.aliased_name
    alias: (identifier) @from.alias))
""")


def _text(node: Node, src: bytes) -> str:
    return src[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def _sig(node: Node, src: bytes) -> str:
    return _text(node, src).split("\n")[0].rstrip(":").strip()[:200]


def _is_method(node: Node) -> bool:
    """True if this function_definition is nested inside a class_definition."""
    parent = node.parent
    while parent:
        if parent.type == "class_definition":
            return True
        parent = parent.parent
    return False


def parse(src: bytes, _language: str = "python") -> List[Dict[str, Any]]:
    tree = _PARSER.parse(src)

    symbols: List[Dict[str, Any]] = []
    imports: List[Dict[str, Any]] = []

    # ── Symbols: extract name via node field (no zip, no ordering assumption) ─
    captures = _DEF_QUERY.captures(tree.root_node)

    for node in captures.get("func.def", []):
        name_node = node.child_by_field_name("name")
        if not name_node:
            continue
        symbols.append({
            "name": _text(name_node, src),
            "kind": "method" if _is_method(node) else "function",
            "line_start": node.start_point[0] + 1,
            "line_end": node.end_point[0] + 1,
            "signature": _sig(node, src),
        })

    for node in captures.get("class.def", []):
        name_node = node.child_by_field_name("name")
        if not name_node:
            continue
        symbols.append({
            "name": _text(name_node, src),
            "kind": "class",
            "line_start": node.start_point[0] + 1,
            "line_end": node.end_point[0] + 1,
            "signature": _sig(node, src),
        })

    # ── Imports ───────────────────────────────────────────────────────────────
    imp_captures = _IMPORT_QUERY.captures(tree.root_node)

    for node in imp_captures.get("import.name", []):
        imports.append({"module": _text(node, src), "alias": "", "line": node.start_point[0] + 1})

    from_modules = imp_captures.get("from.module", []) + imp_captures.get("from.module2", [])
    mod_by_line: Dict[int, str] = {}
    for n in from_modules:
        mod_by_line[n.start_point[0]] = _text(n, src)

    for node in imp_captures.get("from.name", []):
        mod = mod_by_line.get(node.start_point[0], "")
        imports.append({"module": mod, "alias": _text(node, src), "line": node.start_point[0] + 1})

    for name_node, alias_node in zip(
        imp_captures.get("from.aliased_name", []),
        imp_captures.get("from.alias", []),
    ):
        imports.append({
            "module": _text(name_node, src),
            "alias": _text(alias_node, src),
            "line": name_node.start_point[0] + 1,
        })

    return [{"symbols": symbols, "imports": imports}]
