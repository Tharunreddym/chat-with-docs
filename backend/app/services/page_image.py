"""Draws a PDF page with the cited passage marked."""

import re
from pathlib import Path

import pymupdf

COLOR = (1, 0.85, 0.2)


def _plain(word: str) -> str:
    return re.sub(r"\W+", "", word).lower()


def find_passage(page_words: list[str], passage: str) -> range | None:
    """Position of a passage in the words of a page. Line breaks and punctuation do not matter."""
    target = [w for w in map(_plain, passage.split()) if w]
    places = [(i, w) for i, w in enumerate(map(_plain, page_words)) if w]
    plain = [w for _, w in places]
    # A passage may start or end inside a word. Then the first and last one do not have to match.
    for wanted in (target, target[1:-1]):
        for start in range(len(plain) - len(wanted) + 1):
            if wanted and plain[start : start + len(wanted)] == wanted:
                return range(places[start][0], places[start + len(wanted) - 1][0] + 1)
    return None


def draw_page(path: Path, number: int, passage: str | None, zoom: float = 2.0) -> bytes:
    with pymupdf.open(path) as pdf:
        page = pdf[number - 1]
        found = page.get_text("words", sort=True)
        span = find_passage([w[4] for w in found], passage) if passage else None
        if span:
            lines: dict[tuple[int, int], pymupdf.Rect] = {}
            for i in span:
                x0, y0, x1, y1, _, block, line, _ = found[i]
                lines.setdefault((block, line), pymupdf.Rect(x0, y0, x1, y1)).include_rect((x0, y0, x1, y1))
            for box in lines.values():
                page.draw_rect(box + (-2, -1, 2, 1), color=None, fill=COLOR, fill_opacity=0.4)
        return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")
