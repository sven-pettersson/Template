"""Text normalization shared by the whole backend (extractors, chunking, prompts).

normalize_text() turns text from PDFs, uploads or other sources into clean,
predictable text:
  - Unicode NFKC: ligatures (ﬁ -> fi), full-width and compatibility characters
  - page breaks (form feed), vertical tabs and Unicode line/paragraph
    separators become line breaks; \r\n and \r become \n
  - control characters, zero-width and other invisible format characters, the
    soft hyphen and the replacement character (U+FFFD) are removed
  - special spaces (no-break, thin, ideographic, ...) become a normal space
    and a tab becomes four spaces
  - repeated spaces inside a line are collapsed to one (indentation at the
    start of a line is kept), spaces at line ends are removed and more than
    one empty line in a row is reduced to one

normalize_line() does the same but returns a single line (for titles, labels).
Both are idempotent: normalizing twice gives the same result.
"""

import re
import unicodedata

# Characters that mean "new line or new page" in different sources.
_LINE_BREAKS = str.maketrans({
    "\f": "\n",      # form feed = page break (common in PDFs)
    "\v": "\n",      # vertical tab
    "\u0085": "\n",  # next line (NEL)
    " ": "\n",  # line separator
    " ": "\n",  # paragraph separator
})

_INNER_SPACES_RE = re.compile(r"(?<=\S) {2,}")
_TRAILING_SPACES_RE = re.compile(r" +$", re.MULTILINE)
_MANY_NEWLINES_RE = re.compile(r"\n{3,}")
_WHITESPACE_RE = re.compile(r"\s+")


def _map_char(char: str) -> str:
    """Keep a character, turn it into spaces, or drop it."""
    if char == "\n":
        return char
    if char == "\t":
        return "    "
    if char == "�":  # replacement character from broken decoding
        return ""
    category = unicodedata.category(char)
    if category == "Zs":  # any kind of space (no-break, thin, em, ideographic, ...)
        return " "
    if category in ("Cc", "Cf", "Cs", "Co", "Cn"):
        # control, format (zero-width, soft hyphen, BOM, bidi marks),
        # surrogates, private use and unassigned characters
        return ""
    return char


def normalize_text(text: str | None) -> str:
    """Return clean text with \\n line breaks and at most one empty line in a row."""
    if not text:
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n").translate(_LINE_BREAKS)
    text = unicodedata.normalize("NFKC", text)
    text = "".join(_map_char(char) for char in text)
    text = _INNER_SPACES_RE.sub(" ", text)
    text = _TRAILING_SPACES_RE.sub("", text)
    text = _MANY_NEWLINES_RE.sub("\n\n", text)
    return text.strip("\n").rstrip()


def normalize_line(text: str | None) -> str:
    """Like normalize_text, but all whitespace (also line breaks) becomes one space."""
    return _WHITESPACE_RE.sub(" ", normalize_text(text)).strip()
