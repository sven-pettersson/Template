"""Unit tests for app.chunking (stdlib only, runs without backend deps)."""

from types import SimpleNamespace

import pytest

from app.chunking import chunk_sections, chunk_text

PARAGRAPHS = (
    "First paragraph has some words. It ends here.\n\n"
    "Second paragraph is a bit longer and keeps going for a while. Another sentence follows! And one more?\n"
    "A new line starts here and continues with more words to fill."
)


def test_short_text_is_one_chunk():
    assert [(c.text, c.start, c.end) for c in chunk_text("  Hello world  ", 100, 10)] == [("Hello world", 2, 13)]


@pytest.mark.parametrize("text", [None, "", "   \n\n  "])
def test_empty_text_gives_no_chunks(text):
    assert chunk_text(text, 100, 10) == []


def test_offsets_point_at_the_chunk_text():
    for chunk in chunk_text(PARAGRAPHS, 80, 20):
        assert PARAGRAPHS[chunk.start:chunk.end] == chunk.text
        assert len(chunk.text) <= 80
        assert chunk.text == chunk.text.strip()


def test_prefers_paragraph_then_sentence_then_line_breaks():
    chunks = [c.text for c in chunk_text(PARAGRAPHS, 80, 0)]
    assert chunks[0] == "First paragraph has some words. It ends here."  # paragraph break
    assert chunks[1].endswith("for a while.")  # sentence end
    assert chunks[2] == "Another sentence follows! And one more?"  # line break
    assert chunks[3].startswith("A new line")


def test_overlap_repeats_whole_words_from_the_previous_chunk():
    chunks = chunk_text(PARAGRAPHS, 80, 20)
    for previous, current in zip(chunks, chunks[1:]):
        assert previous.start < current.start < previous.end  # overlaps
        assert previous.end - current.start <= 20
        assert PARAGRAPHS[current.start - 1].isspace()  # starts at a word


def test_no_overlap_gives_adjacent_chunks():
    chunks = chunk_text("word " * 100, 50, 0)
    assert all(b.start >= a.end for a, b in zip(chunks, chunks[1:]))
    assert " ".join(c.text for c in chunks) == ("word " * 100).strip()


def test_word_longer_than_size_is_split():
    chunks = chunk_text("x" * 250, 100, 10)
    assert [len(c.text) for c in chunks] == [100, 100, 50]
    assert "".join(c.text for c in chunks) == "x" * 250


def test_all_text_is_covered():
    text = " ".join(f"word{i}." for i in range(500))
    chunks = chunk_text(text, 120, 30)
    covered = set()
    for chunk in chunks:
        covered.update(range(chunk.start, chunk.end))
    assert all(i in covered for i, char in enumerate(text) if not char.isspace())


@pytest.mark.parametrize(("size", "overlap"), [(0, 0), (100, 100), (100, 150), (100, -1)])
def test_invalid_settings(size, overlap):
    with pytest.raises(ValueError):
        chunk_text("text", size, overlap)


def test_chunks_never_cross_sections_and_keep_metadata():
    sections = [
        SimpleNamespace(id=10, text="Page one text. " * 10, meta={"page": 1}),
        SimpleNamespace(id=11, text="", meta={"page": 2}),
        SimpleNamespace(id=12, text="Page three.", meta={"page": 3}),
    ]
    chunks = chunk_sections(sections, 100, 10)
    assert {c.section_id for c in chunks} == {10, 12}
    assert all(c.metadata == {"page": 1} for c in chunks if c.section_id == 10)
    assert chunks[-1].text == "Page three." and chunks[-1].metadata == {"page": 3}
    assert all(sections[0].text[c.start:c.end] == c.text for c in chunks if c.section_id == 10)
    chunks[0].metadata["changed"] = True
    assert sections[0].meta == {"page": 1}  # a copy, not the section's dict
