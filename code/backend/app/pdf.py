"""Extract text from PDF files (pure logic, no FastAPI)."""

import io
import logging
from dataclasses import dataclass, field

from pypdf import PdfReader
from pypdf.errors import FileNotDecryptedError, PdfReadError

from app.textclean import normalize_line, normalize_text

PDF_MAGIC = b"%PDF-"

# pypdf logs warnings for slightly broken files it can still read.
logging.getLogger("pypdf").setLevel(logging.ERROR)


class PdfError(Exception):
    """Base class for all PDF errors."""


class NotAPdfError(PdfError):
    """The data does not start with the PDF header."""


class EncryptedPdfError(PdfError):
    """The PDF is encrypted and cannot be opened without a password."""


class InvalidPdfError(PdfError):
    """The data looks like a PDF but cannot be read."""


# Document info fields copied to PdfText.metadata (PDF key -> our key).
INFO_FIELDS = {"/Title": "title", "/Author": "author", "/Subject": "subject",
               "/Creator": "creator", "/Producer": "producer"}


@dataclass(frozen=True)
class PdfText:
    pages: list[str]
    metadata: dict[str, str] = field(default_factory=dict)

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def text(self) -> str:
        return "\n\n".join(self.pages)

    @property
    def has_text(self) -> bool:
        return any(page.strip() for page in self.pages)


def extract_text(data: bytes) -> PdfText:
    """Return the text of every page. Pages without a text layer give ""."""
    # Some files have a few bytes before the header, which readers accept.
    if PDF_MAGIC not in data[:1024]:
        raise NotAPdfError("The file is not a PDF")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise EncryptedPdfError("The PDF is password protected")
        pages = [normalize_text(page.extract_text()) for page in reader.pages]
        metadata = _info(reader)
    except PdfError:
        raise
    except FileNotDecryptedError as error:
        raise EncryptedPdfError("The PDF is password protected") from error
    except (PdfReadError, ValueError, KeyError, TypeError, AttributeError, IndexError) as error:
        raise InvalidPdfError("The PDF could not be read") from error
    return PdfText(pages=pages, metadata=metadata)


def _info(reader: PdfReader) -> dict[str, str]:
    """Non-empty text fields from the PDF's document info dictionary."""
    info = reader.metadata or {}
    result = {}
    for key, name in INFO_FIELDS.items():
        value = info.get(key)
        if isinstance(value, str) and normalize_line(value):
            result[name] = normalize_line(value)
    return result
