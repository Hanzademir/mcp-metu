"""Safe local file storage and text extraction for downloaded ODTUClass materials."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup
from docx import Document
from pypdf import PdfReader

from mcp_metu.config import MAX_EXTRACTED_CHARS

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_TEXT_EXTENSIONS = {
    ".txt",
    ".md",
    ".csv",
    ".json",
    ".xml",
    ".yaml",
    ".yml",
    ".py",
    ".c",
    ".h",
    ".cpp",
    ".hpp",
    ".java",
    ".js",
    ".ts",
    ".m",
    ".sql",
    ".tex",
    ".sh",
    ".ps1",
}


def sanitize_filename(name: str) -> str:
    """Convert an arbitrary filename into a safe single-segment local filename."""
    base = Path(name).name.strip()
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    return cleaned or "download.bin"


def extract_text_from_file(path: Path, *, max_chars: int = MAX_EXTRACTED_CHARS) -> dict[str, Any]:
    """Extract readable text from a downloaded PDF, DOCX, HTML, or plain-text file."""
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    suffix = path.suffix.lower()
    text = ""
    page_count: int | None = None

    if suffix == ".pdf":
        reader = PdfReader(str(path))
        page_count = len(reader.pages)
        parts: list[str] = []
        total = 0
        for idx, page in enumerate(reader.pages, start=1):
            page_text = (page.extract_text() or "").strip()
            if page_text:
                chunk = f"--- Page {idx} ---\n{page_text}"
                parts.append(chunk)
                total += len(chunk)
                if total >= max_chars:
                    break
        text = "\n\n".join(parts)
    elif suffix == ".docx":
        doc = Document(str(path))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        text = "\n".join(paragraphs)
    elif suffix in {".html", ".htm"}:
        raw = path.read_text(encoding="utf-8", errors="replace")
        soup = BeautifulSoup(raw, "html.parser")
        text = soup.get_text("\n", strip=True)
    elif suffix in _TEXT_EXTENSIONS:
        text = path.read_text(encoding="utf-8", errors="replace")
    else:
        return {
            "path": str(path),
            "extension": suffix,
            "supported": False,
            "message": f"Binary or unsupported format ({suffix}). File is saved locally at {path}.",
        }

    truncated = len(text) > max_chars
    if truncated:
        text = text[:max_chars] + "\n\n[... truncated ...]"

    result: dict[str, Any] = {
        "path": str(path),
        "extension": suffix,
        "supported": True,
        "truncated": truncated,
        "char_count": len(text),
        "text": text,
    }
    if page_count is not None:
        result["page_count"] = page_count
    return result
