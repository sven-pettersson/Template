"""Turn an uploaded file into a generic document: metadata + ordered sections.

Every source type produces the same Extracted structure, so storage, the API
and the coming chunking/embedding step do not depend on the file format.
To support a new format, add a function to EXTRACTORS.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import PurePath

from app.pdf import PDF_MAGIC, extract_text
from app.textclean import normalize_line, normalize_text

TEXT_SUFFIXES = {".txt": "text", ".text": "text", ".md": "markdown", ".markdown": "markdown"}


class UnsupportedTypeError(Exception):
    """No extractor can handle the file."""


@dataclass(frozen=True)
class ExtractedSection:
    kind: str  # "page", "body", later "heading", "paragraph", ...
    text: str
    label: str | None = None
    metadata: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Extracted:
    source_type: str  # "pdf", "text", "markdown", ...
    title: str
    mime_type: str
    sections: list[ExtractedSection]
    metadata: dict = field(default_factory=dict)


def _title_from_filename(filename: str | None, fallback: str) -> str:
    stem = normalize_line(PurePath(filename or "").stem)
    return stem or fallback


def extract_pdf(filename: str | None, data: bytes) -> Extracted:
    pdf = extract_text(data)  # raises NotAPdfError/EncryptedPdfError/InvalidPdfError
    sections = [
        ExtractedSection(kind="page", label=f"Page {number}", text=text, metadata={"page": number})
        for number, text in enumerate(pdf.pages, start=1)
    ]
    metadata = {"page_count": pdf.page_count, "has_text": pdf.has_text, **pdf.metadata}
    title = pdf.metadata.get("title") or _title_from_filename(filename, "Untitled PDF")
    return Extracted("pdf", normalize_line(title), "application/pdf", sections, metadata)


def extract_plain_text(filename: str | None, data: bytes) -> Extracted:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise UnsupportedTypeError("Text files must be UTF-8") from error
    source_type = TEXT_SUFFIXES.get(PurePath(filename or "").suffix.lower(), "text")
    mime_type = "text/markdown" if source_type == "markdown" else "text/plain"
    text = normalize_text(text)
    return Extracted(
        source_type,
        _title_from_filename(filename, "Untitled text"),
        mime_type,
        [ExtractedSection(kind="body", text=text)],
        {"line_count": text.count("\n") + 1 if text else 0},
    )


def _is_pdf(filename: str | None, content_type: str | None, data: bytes) -> bool:
    return PDF_MAGIC in data[:1024]


def _is_text(filename: str | None, content_type: str | None, data: bytes) -> bool:
    if b"\x00" in data[:8192]:
        return False  # binary
    suffix = PurePath(filename or "").suffix.lower()
    return suffix in TEXT_SUFFIXES or (content_type or "").startswith("text/")


# Checked in order; the first matching detector wins.
EXTRACTORS: list[tuple[Callable[[str | None, str | None, bytes], bool], Callable[[str | None, bytes], Extracted]]] = [
    (_is_pdf, extract_pdf),
    (_is_text, extract_plain_text),
]


def extract(filename: str | None, content_type: str | None, data: bytes) -> Extracted:
    for matches, extractor in EXTRACTORS:
        if matches(filename, content_type, data):
            return extractor(filename, data)
    raise UnsupportedTypeError("Unsupported file type. Supported: PDF, .txt, .md")
