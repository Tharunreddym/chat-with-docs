"""Turns files into pages of plain text."""

import re
from collections.abc import Iterator
from pathlib import Path

import docx
import pymupdf
from docx.table import Table

PART_LENGTH = 3000


class UnreadableDocument(Exception):
    """The message is shown to the person who uploaded the file."""


def detect_kind(filename: str, head: bytes) -> str | None:
    """Goes by the content, not only by the name. Returns None for files we cannot read."""
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf" and b"%PDF-" in head[:1024]:
        return "pdf"
    if suffix == ".docx" and head.startswith(b"PK"):
        return "docx"
    if suffix in {".txt", ".md"} and b"\x00" not in head:
        return suffix[1:]
    return None


def read_pages(path: Path, kind: str, max_pages: int) -> list[str]:
    try:
        pages = {"pdf": _read_pdf, "docx": _read_docx, "txt": _read_text, "md": _read_text}[kind](path, max_pages)
    except UnreadableDocument:
        raise
    except Exception as exc:
        raise UnreadableDocument("The file is damaged or not what its name says.") from exc
    if not any(page.strip() for page in pages):
        hint = " It may be a scan, which has pictures instead of text." if kind == "pdf" else ""
        raise UnreadableDocument(f"There is no text in this file.{hint}")
    return pages


def _read_pdf(path: Path, max_pages: int) -> list[str]:
    with pymupdf.open(path) as pdf:
        if pdf.needs_pass:
            raise UnreadableDocument("This PDF has a password. Remove it and upload the file again.")
        if len(pdf) > max_pages:
            raise UnreadableDocument(f"This PDF has {len(pdf)} pages. The limit is {max_pages}.")
        return [page.get_text(sort=True) for page in pdf]


def _read_docx(path: Path, _max_pages: int) -> list[str]:
    return split_into_parts(_docx_blocks(docx.Document(str(path))))


def _docx_blocks(document) -> Iterator[str]:
    for item in document.iter_inner_content():
        if isinstance(item, Table):
            for row in item.rows:
                # A merged cell appears once per column it covers.
                cells = list(dict.fromkeys(cell.text.strip() for cell in row.cells))
                yield " | ".join(cell for cell in cells if cell)
        else:
            yield item.text


def _read_text(path: Path, _max_pages: int) -> list[str]:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    return split_into_parts(re.split(r"\n\s*\n", text.replace("\r\n", "\n")))


def split_into_parts(blocks: Iterator[str] | list[str]) -> list[str]:
    """Word and text files have no pages, so paragraphs are grouped into parts of similar length."""
    parts, current, length = [], [], 0
    for block in blocks:
        block = block.strip()
        if not block:
            continue
        if current and length + len(block) > PART_LENGTH:
            parts.append("\n\n".join(current))
            current, length = [], 0
        current.append(block)
        length += len(block) + 2
    if current:
        parts.append("\n\n".join(current))
    return parts
