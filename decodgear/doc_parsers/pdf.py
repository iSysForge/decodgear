"""PDF parser — extracts text by page using pdfplumber."""

from pathlib import Path
from typing import List, Dict, Any


def parse_pdf(path: Path) -> List[Dict[str, Any]]:
    import pdfplumber

    chunks = []
    with pdfplumber.open(str(path)) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            text = page.extract_text() or ""
            text = text.strip()
            if not text:
                continue

            # Split into paragraphs on blank lines
            paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
            current_heading = ""

            for para in paragraphs:
                # Heuristic: short ALL-CAPS or title-case lines are headings
                first_line = para.splitlines()[0] if para.splitlines() else para
                if _looks_like_heading(first_line):
                    current_heading = first_line
                    body = "\n".join(para.splitlines()[1:]).strip()
                    if not body:
                        continue
                else:
                    body = para

                chunks.append({
                    "title":   current_heading or path.stem,
                    "body":    body,
                    "page":    page_num,
                    "section": current_heading,
                })

    return chunks


def _looks_like_heading(line: str) -> bool:
    line = line.strip()
    if not line or len(line) > 120:
        return False
    words = line.split()
    if len(words) > 12:
        return False
    # All caps heading
    if line.isupper() and len(words) >= 1:
        return True
    # Numbered section: "1.2 Introduction" or "Section 3 —"
    import re
    if re.match(r"^(\d+[\.\d]*)\s+\S", line):
        return True
    # Title-case (most words capitalised, short)
    if sum(1 for w in words if w and w[0].isupper()) >= len(words) * 0.6 and len(words) <= 8:
        return True
    return False
