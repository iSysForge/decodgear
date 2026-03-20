"""TypeScript / TSX parser using tree-sitter — name extracted via node field."""

from typing import List, Dict, Any
import tree_sitter_typescript as tst
from tree_sitter import Language, Parser, Node

_TS_LANG = Language(tst.language_typescript())
_TSX_LANG = Language(tst.language_tsx())
_TS_PARSER = Parser(_TS_LANG)
_TSX_PARSER = Parser(_TSX_LANG)


def _def_query(lang: Language):
    return lang.query("""
(function_declaration) @func.def
(method_definition) @method.def
(class_declaration) @class.def
(interface_declaration) @iface.def
(type_alias_declaration) @type.def
(export_statement declaration: (function_declaration) @export.func.def)
(lexical_declaration
  (variable_declarator
    name: (identifier) @arrow.name
    value: (arrow_function) @arrow.def))
""")


def _import_query(lang: Language):
    return lang.query("""
(import_statement source: (string) @import.source)
""")


def _text(node: Node, src: bytes) -> str:
    return src[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def _sig(node: Node, src: bytes) -> str:
    return _text(node, src).split("\n")[0].rstrip("{").strip()[:200]


def _name_field(node: Node, src: bytes, field: str = "name") -> str:
    """Extract a named field child as text, or '' if not found."""
    child = node.child_by_field_name(field)
    return _text(child, src) if child else ""


def parse(src: bytes, language: str = "typescript") -> List[Dict[str, Any]]:
    parser = _TSX_PARSER if language == "tsx" else _TS_PARSER
    lang = _TSX_LANG if language == "tsx" else _TS_LANG

    tree = parser.parse(src)
    captures = _def_query(lang).captures(tree.root_node)
    imp_captures = _import_query(lang).captures(tree.root_node)

    symbols: List[Dict[str, Any]] = []
    imports: List[Dict[str, Any]] = []

    for node in captures.get("func.def", []):
        name = _name_field(node, src)
        if name:
            symbols.append({"name": name, "kind": "function",
                            "line_start": node.start_point[0] + 1,
                            "line_end": node.end_point[0] + 1,
                            "signature": _sig(node, src)})

    for node in captures.get("method.def", []):
        name = _name_field(node, src)
        if name:
            symbols.append({"name": name, "kind": "method",
                            "line_start": node.start_point[0] + 1,
                            "line_end": node.end_point[0] + 1,
                            "signature": _sig(node, src)})

    for node in captures.get("class.def", []):
        name = _name_field(node, src)
        if name:
            symbols.append({"name": name, "kind": "class",
                            "line_start": node.start_point[0] + 1,
                            "line_end": node.end_point[0] + 1,
                            "signature": _sig(node, src)})

    for node in captures.get("iface.def", []):
        name = _name_field(node, src)
        if name:
            symbols.append({"name": name, "kind": "interface",
                            "line_start": node.start_point[0] + 1,
                            "line_end": node.end_point[0] + 1,
                            "signature": _sig(node, src)})

    for node in captures.get("type.def", []):
        name = _name_field(node, src)
        if name:
            symbols.append({"name": name, "kind": "type",
                            "line_start": node.start_point[0] + 1,
                            "line_end": node.end_point[0] + 1,
                            "signature": _sig(node, src)})

    for node in captures.get("export.func.def", []):
        name = _name_field(node, src)
        if name:
            symbols.append({"name": name, "kind": "function",
                            "line_start": node.start_point[0] + 1,
                            "line_end": node.end_point[0] + 1,
                            "signature": _sig(node, src)})

    for node, name_text in zip(captures.get("arrow.def", []), [_text(n, src) for n in captures.get("arrow.name", [])]):
        symbols.append({"name": name_text, "kind": "function",
                        "line_start": node.start_point[0] + 1,
                        "line_end": node.end_point[0] + 1,
                        "signature": _sig(node, src)})

    for node in imp_captures.get("import.source", []):
        imports.append({"module": _text(node, src).strip("'\""),
                        "alias": "", "line": node.start_point[0] + 1})

    return [{"symbols": symbols, "imports": imports}]
