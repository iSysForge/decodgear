"""JavaScript / JSX parser using tree-sitter — name extracted via node field."""

from typing import List, Dict, Any
import tree_sitter_javascript as tsj
from tree_sitter import Language, Parser, Node

_LANG = Language(tsj.language())
_PARSER = Parser(_LANG)

_DEF_QUERY = _LANG.query("""
(function_declaration) @func.def
(method_definition) @method.def
(class_declaration) @class.def
(generator_function_declaration) @func.def
(export_statement declaration: (function_declaration) @export.func.def)
(export_statement declaration: (class_declaration) @export.class.def)
(lexical_declaration
  (variable_declarator
    name: (identifier) @arrow.name
    value: (arrow_function) @arrow.def))
""")

_IMPORT_QUERY = _LANG.query("""
(import_statement source: (string) @import.source)
(call_expression
  function: (identifier) @require.call
  arguments: (arguments (string) @require.source))
""")


def _text(node: Node, src: bytes) -> str:
    return src[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def _sig(node: Node, src: bytes) -> str:
    return _text(node, src).split("\n")[0].rstrip("{").strip()[:200]


def _name(node: Node, src: bytes, field: str = "name") -> str:
    child = node.child_by_field_name(field)
    return _text(child, src) if child else ""


def parse(src: bytes, _language: str = "javascript") -> List[Dict[str, Any]]:
    tree = _PARSER.parse(src)
    captures = _DEF_QUERY.captures(tree.root_node)
    imp_captures = _IMPORT_QUERY.captures(tree.root_node)

    symbols: List[Dict[str, Any]] = []
    imports: List[Dict[str, Any]] = []

    for node in captures.get("func.def", []) + captures.get("export.func.def", []):
        n = _name(node, src)
        if n:
            symbols.append({"name": n, "kind": "function",
                            "line_start": node.start_point[0] + 1,
                            "line_end": node.end_point[0] + 1,
                            "signature": _sig(node, src)})

    for node in captures.get("method.def", []):
        n = _name(node, src)
        if n:
            symbols.append({"name": n, "kind": "method",
                            "line_start": node.start_point[0] + 1,
                            "line_end": node.end_point[0] + 1,
                            "signature": _sig(node, src)})

    for node in captures.get("class.def", []) + captures.get("export.class.def", []):
        n = _name(node, src)
        if n:
            symbols.append({"name": n, "kind": "class",
                            "line_start": node.start_point[0] + 1,
                            "line_end": node.end_point[0] + 1,
                            "signature": _sig(node, src)})

    for node, name_node in zip(captures.get("arrow.def", []), captures.get("arrow.name", [])):
        symbols.append({"name": _text(name_node, src), "kind": "function",
                        "line_start": node.start_point[0] + 1,
                        "line_end": node.end_point[0] + 1,
                        "signature": _sig(node, src)})

    for node in imp_captures.get("import.source", []):
        imports.append({"module": _text(node, src).strip("'\""),
                        "alias": "", "line": node.start_point[0] + 1})

    calls = imp_captures.get("require.call", [])
    sources = imp_captures.get("require.source", [])
    for call_node, src_node in zip(calls, sources):
        if _text(call_node, src) == "require":
            imports.append({"module": _text(src_node, src).strip("'\""),
                            "alias": "", "line": src_node.start_point[0] + 1})

    return [{"symbols": symbols, "imports": imports}]
