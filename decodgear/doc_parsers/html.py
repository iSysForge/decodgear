"""HTML parser — extracts text blocks using BeautifulSoup."""

from pathlib import Path
from typing import List, Dict, Any

_HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
_BLOCK_TAGS   = {"p", "li", "td", "th", "pre", "blockquote", "dt", "dd"}


def parse_html(path: Path) -> List[Dict[str, Any]]:
    from bs4 import BeautifulSoup

    html = path.read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(html, "lxml")

    # Strip scripts/styles
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()

    chunks = []
    current_heading = soup.title.string.strip() if soup.title and soup.title.string else path.stem
    buffer: List[str] = []

    def _flush():
        text = " ".join(buffer).strip()
        if text:
            chunks.append({
                "title":   current_heading,
                "body":    text,
                "page":    0,
                "section": current_heading,
            })
        buffer.clear()

    for tag in soup.find_all(True):
        name = tag.name.lower() if tag.name else ""
        if name in _HEADING_TAGS:
            _flush()
            current_heading = tag.get_text(separator=" ", strip=True)
        elif name in _BLOCK_TAGS:
            text = tag.get_text(separator=" ", strip=True)
            if text:
                buffer.append(text)

    _flush()
    return chunks
