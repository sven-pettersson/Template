"""Unit tests for app.textclean (stdlib only, runs without backend deps)."""

import pytest

from app.textclean import normalize_line, normalize_text


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # page breaks and other line/paragraph separators become line breaks
        ("page one\fpage two", "page one\npage two"),
        ("a\vb", "a\nb"),
        ("a b c\u0085d", "a\nb\nc\nd"),
        # Windows and old Mac line endings
        ("a\r\nb\rc", "a\nb\nc"),
        # control characters, NUL and the replacement character are removed
        ("a\x00b\x07c\x1bd�e", "abcde"),
        # zero-width, soft hyphen, BOM, word joiner and bidi marks are removed
        ("zero​width‌‍join⁠er", "zerowidthjoiner"),
        ("hyph­enation", "hyphenation"),
        ("﻿start", "start"),
        ("left‎right‏", "leftright"),
        # special spaces become a normal space
        ("no break thin space em space ideo　graphic", "no break thin space em space ideo graphic"),
        # ligatures and compatibility characters (NFKC)
        ("ﬁnance ﬂoor", "finance floor"),
        ("ＡＢＣ１２３", "ABC123"),
        # spaces inside a line collapse, trailing spaces go
        ("too    many   spaces   \nnext", "too many spaces\nnext"),
        # at most one empty line in a row
        ("a\n\n\n\n\nb", "a\n\nb"),
        ("a\n \n\t\n \nb", "a\n\nb"),
        # surrounding blank lines go
        ("\n\n  \ntext\n\n", "text"),
    ],
)
def test_normalize_text(raw, expected):
    assert normalize_text(raw) == expected


def test_indentation_is_kept():
    code = "list:\n  - item\n    - nested\n\n    code block"
    assert normalize_text(code) == code


def test_tab_becomes_four_spaces():
    assert normalize_text("\tindented\tword") == "    indented word"


def test_letters_outside_ascii_are_kept():
    text = "Åäö é ñ 你好 Привет 😀"
    assert normalize_text(text) == text


@pytest.mark.parametrize("raw", [None, "", "   ", "\f\f\n​"])
def test_empty_input_gives_empty_string(raw):
    assert normalize_text(raw) == ""


@pytest.mark.parametrize(
    "raw",
    ["page\fbreak​ and more   spaces\r\n\n\n\nend ", "ﬁne\tline x", ""],
)
def test_normalizing_twice_gives_the_same_result(raw):
    once = normalize_text(raw)
    assert normalize_text(once) == once
    assert normalize_line(normalize_line(raw)) == normalize_line(raw)


def test_normalize_line_gives_one_line():
    assert normalize_line("  Annual\fReport\n\n2024\t(draft)​ ") == "Annual Report 2024 (draft)"
    assert normalize_line(None) == ""
