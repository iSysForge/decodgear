"""JavaScript / JSX parser using tree-sitter."""

from typing import List, Dict, Any
import tree_sitter_javascript as tsj
from tree_sitter import Language, Parser, Node

_LANG = Language(tsj.language())
_PARSER = Parser(_LANG)

_QUERY = _LANG.query("""
(function_declaration
  name: (identifier) @func.name) @func.def

(method_definition
  name: (property_identifier) @method.name) @method.def

(class_declaration
  name: (identifier) @class.name) @class.def

(lexical_declaration
  (variable_declarator
    name: (identifier) @var.name
    value: (arrow_function))) @arrow.def

(import_statement
  source: (string) @import.source) @import.stmt

(call_expression
  function: (identifier) @require.call
  arguments: (arguments (string) @require.source))
""")


def _node_text(node: Node, src: bytes) -> str:
    return src[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def _sig(node: Node, src: bytes) -> str:
    return _node_text(node, src).split("\n")[0].rstrip("{").strip()[:200]


def parse(src: bytes, _language: str = "javascript") -> List[Dict[str, Any]]:
    tree = _PARSER.parse(src)
    captures = _QUERY.captures(tree.root_node)

    symbols: List[Dict[str, Any]] = []
    imports: List[Dict[str, Any]] = []

    for def_node, name_node in zip(captures.get("func.def", []), captures.get("func.name", [])):
        symbols.append({"name": _node_text(name_node, src), "kind": "function",
                        "line_start": def_node.start_point[0] + 1, "line_end": def_node.end_point[0] + 1,
                        "signature": _sig(def_node, src)})

    for def_node, name_node in zip(captures.get("method.def", []), captures.get("method.name", [])):
        symbols.append({"name": _node_text(name_node, src), "kind": "method",
                        "line_start": def_node.start_point[0] + 1, "line_end": def_node.end_point[0] + 1,
                        "signature": _sig(def_node, src)})

    for def_node, name_node in zip(captures.get("class.def", []), captures.get("class.name", [])):
        symbols.append({"name": _node_text(name_node, src), "kind": "class",
                        "line_start": def_node.start_point[0] + 1, "line_end": def_node.end_point[0] + 1,
                        "signature": _sig(def_node, src)})

    for def_node, name_node in zip(captures.get("arrow.def", []), captures.get("var.name", [])):
        symbols.append({"name": _node_text(name_node, src), "kind": "function",
                        "line_start": def_node.start_point[0] + 1, "line_end": def_node.end_point[0] + 1,
                        "signature": _sig(def_node, src)})

    for src_node in captures.get("import.source", []):
        module = _node_text(src_node, src).strip("'\"")
        imports.append({"module": module, "alias": "", "line": src_node.start_point[0] + 1})

    require_calls = captures.get("require.call", [])
    require_sources = captures.get("require.source", [])
    for call_node, src_node in zip(require_calls, require_sources):
        if _node_text(call_node, src) == "require":
            module = _node_text(src_node, src).strip("'\"")
            imports.append({"module": module, "alias": "", "line": src_node.start_point[0] + 1})

    return [{"symbols": symbols, "imports": imports}]
