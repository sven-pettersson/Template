"""Split section text into overlapping chunks for embeddings (stdlib only).

The text is expected to be normalized already (app.textclean). A chunk never
crosses a section boundary, so a search hit can always point to its page.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

# Preferred break points, best first: paragraph, line, sentence end, word.
_BREAKS = (
    re.compile(r"\n\s*\n"),
    re.compile(r"\n"),
    re.compile(r"[.!?…][\"')\]]*\s"),
    re.compile(r"\s"),
)


@dataclass(frozen=True)
class TextChunk:
    text: str
    start: int  # text == source[start:end]
    end: int


@dataclass(frozen=True)
class SectionChunk:
    section_id: int
    text: str
    start: int  # offset in the section text
    end: int  # offset in the section text (the end section's, for AI chunks over a page break)
    metadata: dict = field(default_factory=dict)
    context: str = ""  # embedded before the text (app.embedtext), never shown as source text


def _skip_space(text: str, pos: int) -> int:
    while pos < len(text) and text[pos].isspace():
        pos += 1
    return pos


def _cut(text: str, start: int, size: int) -> int:
    """End of the chunk that starts at `start`: the best break in the window."""
    limit = start + size
    if limit >= len(text):
        return len(text)
    window = text[start:limit + 1]  # +1: a break right after the window still fits
    minimum = size // 3  # do not make tiny chunks just to hit a nice break
    for pattern in _BREAKS:
        ends = [m.end() for m in pattern.finditer(window) if minimum <= m.start() < size]
        if ends:
            return start + min(ends[-1], size)
    return limit  # one very long word: hard split


def _next_start(text: str, start: int, cut: int, overlap: int) -> int:
    """Start of the next chunk: `overlap` characters back, moved to a word start."""
    if overlap <= 0:
        return _skip_space(text, cut)
    pos = max(cut - overlap, start + 1)
    if pos > 0 and not text[pos - 1].isspace():
        space = text.find(" ", pos, cut)
        pos = cut if space == -1 else space
    return _skip_space(text, pos) if pos < cut else _skip_space(text, cut)


def chunk_text(text: str | None, size: int = 1000, overlap: int = 150) -> list[TextChunk]:
    """Split text into chunks of at most `size` characters with `overlap`."""
    if size < 1:
        raise ValueError("size must be at least 1")
    if not 0 <= overlap < size:
        raise ValueError("overlap must be at least 0 and smaller than size")
    if not text or not text.strip():
        return []

    chunks = []
    start = _skip_space(text, 0)
    while start < len(text):
        cut = _cut(text, start, size)
        end = cut
        while end > start and text[end - 1].isspace():
            end -= 1
        chunks.append(TextChunk(text[start:end], start, end))
        if cut >= len(text):
            break
        start = _next_start(text, start, cut, overlap)
    return chunks


def chunk_sections(sections: Iterable, size: int = 1000, overlap: int = 150) -> list[SectionChunk]:
    """Chunk each section (objects with id, text and meta) in order."""
    return [
        SectionChunk(section.id, chunk.text, chunk.start, chunk.end, dict(section.meta or {}))
        for section in sections
        for chunk in chunk_text(section.text, size, overlap)
    ]
