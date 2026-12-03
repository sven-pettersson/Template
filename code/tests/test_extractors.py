"""Unit tests for app.extractors (no database)."""

import pytest

pytest.importorskip("pypdf")

from app.extractors import UnsupportedTypeError, extract  # noqa: E402
from app.pdf import EncryptedPdfError, InvalidPdfError  # noqa: E402
from pdf_samples import make_encrypted_pdf, make_pdf  # noqa: E402


def test_pdf_gives_one_page_section_per_page():
    result = extract("report.pdf", "application/pdf", make_pdf(["One", "", "Three"]))
    assert result.source_type == "pdf"
    assert result.mime_type == "application/pdf"
    assert [(s.kind, s.label, s.text, s.metadata) for s in result.sections] == [
        ("page", "Page 1", "One", {"page": 1}),
        ("page", "Page 2", "", {"page": 2}),
        ("page", "Page 3", "Three", {"page": 3}),
    ]
    assert result.metadata["page_count"] == 3
    assert result.metadata["has_text"] is True


def test_pdf_title_and_author_come_from_metadata():
    result = extract("file.pdf", None, make_pdf(["x"], title="Annual Report", author="Ada"))
    assert result.title == "Annual Report"
    assert result.metadata["title"] == "Annual Report"
    assert result.metadata["author"] == "Ada"


def test_pdf_title_falls_back_to_filename():
    assert extract("annual-report.pdf", None, make_pdf(["x"])).title == "annual-report"
    assert extract(None, None, make_pdf(["x"])).title == "Untitled PDF"


def test_pdf_is_detected_by_content_not_name():
    assert extract("upload.bin", "application/octet-stream", make_pdf(["x"])).source_type == "pdf"


def test_text_file_gives_one_body_section():
    result = extract("notes.txt", "text/plain", "Hello\nworld\n".encode())
    assert result.source_type == "text"
    assert result.title == "notes"
    assert [(s.kind, s.text) for s in result.sections] == [("body", "Hello\nworld")]
    assert result.metadata == {"line_count": 2}


def test_markdown_file():
    result = extract("README.md", None, "# Title\n\nText".encode())
    assert result.source_type == "markdown"
    assert result.mime_type == "text/markdown"


def test_text_content_type_without_known_suffix():
    assert extract("data", "text/csv", b"a,b\n1,2").source_type == "text"


def test_utf8_bom_is_removed():
    assert extract("a.txt", None, "﻿Åäö".encode("utf-8")).sections[0].text == "Åäö"


def test_empty_text_file_gives_empty_section():
    result = extract("empty.txt", None, b"   \n")
    assert result.sections[0].text == ""
    assert result.metadata == {"line_count": 0}


@pytest.mark.parametrize(
    ("filename", "content_type", "data"),
    [
        ("image.png", "image/png", b"\x89PNG\r\n\x1a\n\x00\x00"),
        ("archive.zip", "application/zip", b"PK\x03\x04"),
        ("notes.txt", "text/plain", b"text with \x00 NUL means binary"),
        ("latin1.txt", "text/plain", "Åäö".encode("latin-1")),
    ],
    ids=["png", "zip", "binary-txt", "not-utf8"],
)
def test_unsupported_files(filename, content_type, data):
    with pytest.raises(UnsupportedTypeError):
        extract(filename, content_type, data)


def test_broken_and_encrypted_pdfs_raise_pdf_errors():
    with pytest.raises(InvalidPdfError):
        extract("x.pdf", None, b"%PDF-1.4\ngarbage")
    with pytest.raises(EncryptedPdfError):
        extract("x.pdf", None, make_encrypted_pdf(["secret"]))


def test_windows_text_file_is_stored_with_lf():
    result = extract("win.md", None, b"# Title\r\n\r\nText\r\n")
    assert result.sections[0].text == "# Title\n\nText"
    assert result.metadata == {"line_count": 3}


def test_text_files_and_pdfs_are_normalized():
    """Page breaks and invisible characters never reach the database."""
    # (NUL is not used here: a file with NUL bytes is treated as binary.)
    text = extract("x.txt", None, "a\fb​c d�".encode()).sections[0].text
    assert text == "a\nbc d"
    pdf = extract("x.pdf", None, make_pdf(["one   two"], title="  My\tTitle  "))
    assert pdf.sections[0].text == "one two"
    assert pdf.title == "My Title"
