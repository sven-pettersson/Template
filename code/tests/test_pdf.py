"""Unit tests for app.pdf.extract_text (no database, no FastAPI)."""

import pytest

pytest.importorskip("pypdf")

from app.pdf import EncryptedPdfError, InvalidPdfError, NotAPdfError, extract_text  # noqa: E402
from pdf_samples import make_encrypted_pdf, make_pdf  # noqa: E402


def test_single_page():
    result = extract_text(make_pdf(["Hello PDF"]))
    assert result.page_count == 1
    assert result.pages == ["Hello PDF"]
    assert result.text == "Hello PDF"
    assert result.has_text is True


def test_pages_keep_their_order_and_are_joined_with_blank_line():
    result = extract_text(make_pdf(["First page", "Second page", "Third page"]))
    assert result.pages == ["First page", "Second page", "Third page"]
    assert result.text == "First page\n\nSecond page\n\nThird page"


def test_page_without_text_gives_empty_string():
    result = extract_text(make_pdf(["Text", ""]))
    assert result.pages == ["Text", ""]
    assert result.has_text is True


def test_pdf_without_any_text():
    result = extract_text(make_pdf(["", ""]))
    assert result.page_count == 2
    assert result.text == "\n\n"
    assert result.has_text is False


def test_special_characters():
    assert extract_text(make_pdf([r"a (b) \ c"])).pages == [r"a (b) \ c"]


@pytest.mark.parametrize("data", [b"plain text", b"", b"PK\x03\x04zip", b"<html>no pdf</html>"])
def test_not_a_pdf(data):
    with pytest.raises(NotAPdfError):
        extract_text(data)


@pytest.mark.parametrize("data", [b"%PDF-1.4\ngarbage", b"%PDF-1.4\n" + b"\x00" * 100])
def test_broken_pdf(data):
    with pytest.raises(InvalidPdfError):
        extract_text(data)


def test_truncated_pdf():
    data = make_pdf(["Hello"])
    with pytest.raises(InvalidPdfError):
        extract_text(data[: len(data) // 3])


def test_password_protected_pdf():
    with pytest.raises(EncryptedPdfError):
        extract_text(make_encrypted_pdf(["Secret"]))


def test_encrypted_with_empty_user_password_is_readable():
    assert extract_text(make_encrypted_pdf(["Open"], user_password="")).pages == ["Open"]
