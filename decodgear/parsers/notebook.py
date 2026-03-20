"""
Jupyter notebook parser (.ipynb).

Extracts code cells, concatenates them with cell-boundary markers,
and delegates to the Python parser. Preserves cell index + offset
so line numbers can be mapped back to cell_id/cell_index.
"""

import json
from typing import List, Dict, Any


def parse(src: bytes, _language: str = "notebook") -> List[Dict[str, Any]]:
    try:
        nb = json.loads(src.decode("utf-8", errors="replace"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return []

    cells = nb.get("cells", [])
    code_lines: List[str] = []
    cell_map: List[Dict] = []  # {cell_index, cell_id, start_line (1-based)}

    for idx, cell in enumerate(cells):
        if cell.get("cell_type") != "code":
            continue
        cell_src = cell.get("source", [])
        if isinstance(cell_src, list):
            cell_src = "".join(cell_src)
        if not cell_src.strip():
            continue

        start_line = len(code_lines) + 1
        cell_lines = cell_src.splitlines()
        code_lines.extend(cell_lines)
        code_lines.append("")  # blank separator between cells

        cell_map.append({
            "cell_index": idx,
            "cell_id": cell.get("id", str(idx)),
            "start_line": start_line,
            "end_line": start_line + len(cell_lines) - 1,
        })

    if not code_lines:
        return []

    combined = "\n".join(code_lines).encode("utf-8")

    from .python import parse as py_parse
    results = py_parse(combined, "python")

    if not results:
        return []

    result = results[0]
    # Annotate each symbol with cell context
    for sym in result.get("symbols", []):
        sym["cell_info"] = _find_cell(sym["line_start"], cell_map)
    for imp in result.get("imports", []):
        imp["cell_info"] = _find_cell(imp["line"], cell_map)

    return [result]


def _find_cell(line: int, cell_map: List[Dict]) -> Dict:
    for cell in reversed(cell_map):
        if line >= cell["start_line"]:
            return {"cell_index": cell["cell_index"], "cell_id": cell["cell_id"]}
    return {}
