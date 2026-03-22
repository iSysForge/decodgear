"""Word (.docx) parser — extracts paragraphs and tables using python-docx."""

from pathlib import Path
from typing import List, Dict, Any

_HEADING_STYLES = {
    "heading 1", "heading 2", "heading 3", "heading 4",
    "title", "subtitle",
}


def parse_docx(path: Path) -> List[Dict[str, Any]]:
    from docx import Document as DocxDocument  # python-docx

    doc = DocxDocument(str(path))
    chunks = []
    current_heading = ""
    buffer: List[str] = []

    def _flush(heading: str):
        text = " ".join(buffer).strip()
        if text:
            chunks.append({
                "title":   heading or path.stem,
                "body":    text,
                "page":    0,
                "section": heading,
            })
        buffer.clear()

    for para in doc.paragraphs:
        style_name = para.style.name.lower() if para.style else ""
        text = para.text.strip()
        if not text:
            continue

        if any(style_name.startswith(h) for h in _HEADING_STYLES):
            _flush(current_heading)
            current_heading = text
        else:
            buffer.append(text)

    _flush(current_heading)

    # Tables — flatten cells as extra chunks
    for table in doc.tables:
        rows_text = []
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                rows_text.append(" | ".join(cells))
        if rows_text:
            chunks.append({
                "title":   current_heading or path.stem,
                "body":    "\n".join(rows_text),
                "page":    0,
                "section": current_heading,
            })

    return chunks
