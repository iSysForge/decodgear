"""Plain-text / RST parser — splits on blank lines into chunks."""

from pathlib import Path
from typing import List, Dict, Any


def parse_text(path: Path) -> List[Dict[str, Any]]:
    text = path.read_text(encoding="utf-8", errors="replace")
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]

    chunks = []
    current_heading = path.stem

    for para in paragraphs:
        first_line = para.splitlines()[0].strip()
        # RST-style underlined headings
        if _is_rst_heading(para):
            current_heading = first_line
            continue
        chunks.append({
            "title":   current_heading,
            "body":    para,
            "page":    0,
            "section": current_heading,
        })

    return chunks


def _is_rst_heading(para: str) -> bool:
    lines = para.splitlines()
    if len(lines) < 2:
        return False
    underline = lines[1].strip()
    if not underline:
        return False
    # RST underline chars: = - ~ ^ " ' ` # * + < >
    return len(set(underline)) == 1 and underline[0] in "=-~^\"'`#*+<>" and len(underline) >= len(lines[0].strip()) - 2
