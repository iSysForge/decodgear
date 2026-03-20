"""C / C++ parser using tree-sitter — extracts functions, structs, classes, enums, includes."""

from typing import List, Dict, Any
import tree_sitter_c as tsc
import tree_sitter_cpp as tscpp
from tree_sitter import Language, Parser, Node

_C_LANG = Language(tsc.language())
_CPP_LANG = Language(tscpp.language())
_C_PARSER = Parser(_C_LANG)
_CPP_PARSER = Parser(_CPP_LANG)


def _def_query(lang: Language):
    return lang.query("""
(function_definition
  declarator: (function_declarator
    declarator: (identifier) @func.name)) @func.def

(function_definition
  declarator: (pointer_declarator
    declarator: (function_declarator
      declarator: (identifier) @ptr.func.name))) @ptr.func.def

(struct_specifier
  name: (type_identifier) @struct.name) @struct.def

(enum_specifier
  name: (type_identifier) @enum.name) @enum.def

(type_definition
  declarator: (type_identifier) @typedef.name) @typedef.def

(preproc_include
  path: [(string_literal) (system_lib_string)] @include.path)
""")


def _cpp_query(lang: Language):
    return lang.query("""
(function_definition) @func.def
(class_specifier name: (type_identifier) @class.name) @class.def
(struct_specifier name: (type_identifier) @struct.name) @struct.def
(enum_specifier name: (type_identifier) @enum.name) @enum.def
(namespace_definition name: (namespace_identifier) @ns.name) @ns.def
(preproc_include path: (string_literal) @include.path)
(preproc_include path: (system_lib_string) @include.path)
""")


def _text(node: Node, src: bytes) -> str:
    return src[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def _sig(node: Node, src: bytes) -> str:
    return _text(node, src).split("\n")[0].rstrip("{").strip()[:200]


def parse(src: bytes, language: str = "c") -> List[Dict[str, Any]]:
    is_cpp = language in ("cpp", "c++")
    parser = _CPP_PARSER if is_cpp else _C_PARSER
    lang = _CPP_LANG if is_cpp else _C_LANG

    tree = parser.parse(src)
    captures = ((_cpp_query if is_cpp else _def_query)(lang)).captures(tree.root_node)

    symbols: List[Dict[str, Any]] = []
    imports: List[Dict[str, Any]] = []

    # Functions
    for node in captures.get("func.def", []) + captures.get("ptr.func.def", []) + captures.get("tmpl.func.def", []):
        # get name from first matching capture group
        name_node = (
            captures.get("func.name", [None])[0]
            if node in captures.get("func.def", []) else
            captures.get("ptr.func.name", [None])[0]
            if node in captures.get("ptr.func.def", []) else
            captures.get("tmpl.func.name", [None])[0]
        )
        # Simpler: walk declarator child
        decl = node.child_by_field_name("declarator")
        name = ""
        if decl:
            # function_declarator → declarator
            inner = decl.child_by_field_name("declarator")
            if inner:
                name = _text(inner, src).split("::")[-1]  # strip namespace
        if name:
            symbols.append({"name": name, "kind": "function",
                            "line_start": node.start_point[0] + 1,
                            "line_end": node.end_point[0] + 1,
                            "signature": _sig(node, src)})

    # Structs
    for node in captures.get("struct.def", []):
        name_node = node.child_by_field_name("name")
        if name_node:
            symbols.append({"name": _text(name_node, src), "kind": "struct",
                            "line_start": node.start_point[0] + 1,
                            "line_end": node.end_point[0] + 1,
                            "signature": _sig(node, src)})

    # Classes (C++ only)
    for node in captures.get("class.def", []):
        name_node = node.child_by_field_name("name")
        if name_node:
            symbols.append({"name": _text(name_node, src), "kind": "class",
                            "line_start": node.start_point[0] + 1,
                            "line_end": node.end_point[0] + 1,
                            "signature": _sig(node, src)})

    # Enums
    for node in captures.get("enum.def", []):
        name_node = node.child_by_field_name("name")
        if name_node:
            symbols.append({"name": _text(name_node, src), "kind": "enum",
                            "line_start": node.start_point[0] + 1,
                            "line_end": node.end_point[0] + 1,
                            "signature": _sig(node, src)})

    # Namespaces (C++ only)
    for node in captures.get("ns.def", []):
        name_node = node.child_by_field_name("name")
        if name_node:
            symbols.append({"name": _text(name_node, src), "kind": "namespace",
                            "line_start": node.start_point[0] + 1,
                            "line_end": node.end_point[0] + 1,
                            "signature": _sig(node, src)})

    # Includes → imports
    for node in captures.get("include.path", []):
        path = _text(node, src).strip('"<>')
        imports.append({"module": path, "alias": "", "line": node.start_point[0] + 1})

    return [{"symbols": symbols, "imports": imports}]
