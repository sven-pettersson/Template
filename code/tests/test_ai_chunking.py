"""app.ai_chunking: AI-chosen chunk boundaries on the original text (fake chat, no real AI)."""

import json
from types import SimpleNamespace

import pytest

pytest.importorskip("sqlalchemy")

from app.ai import ProviderError  # noqa: E402
from app.ai_chunking import AIChunkingError, RulebookChunker, find_start, parse_units  # noqa: E402
from embedding_fakes import FakeEmbedRouter  # noqa: E402

PAGE_1 = "Setup. Take 17 coins from the bank.\nShuffle the cards."
PAGE_2 = "Loans. Take 30 coins and lose income. You cannot go below -10."


def sections(*texts):
    return [SimpleNamespace(id=10 + i, text=t, label=f"Page {i + 1}", meta={"page": i + 1})
            for i, t in enumerate(texts)]


def units(*starts, **extra):
    return json.dumps({"units": [{"start": s, "title": f"T{i}", "rule_id": None, "kind": "rule",
                                  "summary": f"About {s}", "keywords": ["k"], **extra}
                                 for i, s in enumerate(starts)]})


@pytest.fixture(autouse=True)
def chunk_env(monkeypatch):
    for name in ("CHUNK_SIZE", "CHUNK_OVERLAP", "AI_CHUNK_TARGET", "AI_CHUNK_MODEL",
                 "AI_CHUNK_WINDOW_CHARS", "AI_CHUNK_MAX_CHARS"):
        monkeypatch.delenv(name, raising=False)


def test_cuts_at_the_starts_and_keeps_the_original_text():
    ai = FakeEmbedRouter(answer=units("Setup. Take 17", "Shuffle the cards", "Loans. Take 30"))
    chunks = RulebookChunker(ai).chunk("Rules", sections(PAGE_1, PAGE_2))
    assert [c.text for c in chunks] == ["Setup. Take 17 coins from the bank.", "Shuffle the cards.", PAGE_2]
    assert [(c.section_id, c.start, c.end) for c in chunks] == [(10, 0, 35), (10, 36, 54), (11, 0, len(PAGE_2))]
    first = chunks[0]
    assert first.metadata == {"strategy": "rulebook", "title": "T0", "rule_id": None, "kind": "rule",
                              "summary": "About Setup. Take 17", "keywords": ["k"], "page": 1, "pages": [1]}
    assert first.context == "Rules – Page 1\nT0\nAbout Setup. Take 17\nKeywords: k"


def test_a_unit_over_a_page_break_lists_both_pages():
    ai = FakeEmbedRouter(answer=units("Setup. Take 17", "Shuffle the cards"))
    chunks = RulebookChunker(ai).chunk("Rules", sections(PAGE_1, PAGE_2))
    last = chunks[-1]
    assert last.text == "Shuffle the cards.\n\n" + PAGE_2
    assert (last.section_id, last.start, last.end) == (10, 36, len(PAGE_2))
    assert last.metadata["pages"] == [1, 2] and last.metadata["end_section_id"] == 11


def test_start_is_found_despite_whitespace_and_case():
    assert find_start("a\nb  Loans.\n  TAKE 30 coins", "loans. take 30", 0) == 5
    assert find_start("x Loans. Take 30 coins", "Loans. Take 30 kronor and more", 0) == 2  # shorter prefix
    assert find_start("Loans. Take 30 coins", "Loans. Give", 0) is None
    assert find_start("Loans here. Loans there.", "Loans", 1) == 12  # from the cursor on


def test_unknown_start_is_merged_with_the_previous_unit():
    ai = FakeEmbedRouter(answer=units("Setup. Take 17", "This text does not exist", "Loans. Take 30"))
    chunks = RulebookChunker(ai).chunk("Rules", sections(PAGE_1, PAGE_2))
    assert [c.text for c in chunks] == [PAGE_1, PAGE_2]


def test_text_before_the_first_start_belongs_to_the_first_unit():
    ai = FakeEmbedRouter(answer=units("Shuffle the cards"))
    chunks = RulebookChunker(ai).chunk("Rules", sections(PAGE_1))
    assert [c.text for c in chunks] == [PAGE_1]


@pytest.mark.parametrize("answer", [
    "```json\n" + units("Setup. Take 17") + "\n```",
    "Here you go: " + units("Setup. Take 17"),
    json.dumps([{"start": "Setup. Take 17", "title": "T"}]),
])
def test_json_is_parsed_from_fences_text_or_a_bare_list(answer):
    assert parse_units(answer)[0]["start"] == "Setup. Take 17"


@pytest.mark.parametrize("answer", ["no json here", "{not json", '{"other": 1}', units("Nowhere in the text")])
def test_unusable_answers_raise(answer):
    with pytest.raises(AIChunkingError):
        RulebookChunker(FakeEmbedRouter(answer=answer)).chunk("Rules", sections(PAGE_1))


def test_ai_errors_are_raised_for_the_fallback():
    with pytest.raises(ProviderError):
        RulebookChunker(FakeEmbedRouter(chat_error=ProviderError("down"))).chunk("Rules", sections(PAGE_1))


def test_too_long_documents_are_not_sent(monkeypatch):
    monkeypatch.setenv("AI_CHUNK_MAX_CHARS", "1000")
    ai = FakeEmbedRouter(answer=units("x"))
    with pytest.raises(AIChunkingError, match="AI_CHUNK_MAX_CHARS"):
        RulebookChunker(ai).chunk("Rules", sections("word " * 300))
    assert ai.chat_calls == []


def test_windows_continue_at_the_last_unit_without_gaps_or_duplicates(monkeypatch):
    monkeypatch.setenv("AI_CHUNK_WINDOW_CHARS", "2000")
    paragraphs = [f"Rule {i}. " + "word " * 60 for i in range(12)]  # ~ 3900 characters
    text = "\n".join(paragraphs)
    # Window 1 sees rules 0-6; its last unit (6) may be cut, so window 2 starts at rule 6.
    ai = FakeEmbedRouter(answer=[units(*[f"Rule {i}." for i in range(7)]),
                                 units(*[f"Rule {i}." for i in range(6, 12)])])
    chunks = RulebookChunker(ai).chunk("Rules", sections(text))
    assert [c.text.split(".")[0] for c in chunks] == [f"Rule {i}" for i in range(12)]
    assert " ".join(c.text for c in chunks).split() == text.split()  # nothing lost or repeated
    assert len(ai.chat_calls) == 2
    assert "Rule 6." in ai.chat_calls[1][0].messages[0].content


def test_a_very_long_unit_is_split_further_with_its_metadata(monkeypatch):
    monkeypatch.setenv("CHUNK_SIZE", "100")
    monkeypatch.setenv("CHUNK_OVERLAP", "0")
    ai = FakeEmbedRouter(answer=units("Rule 1."))
    chunks = RulebookChunker(ai).chunk("Rules", sections("Rule 1. " + "word " * 100))
    assert len(chunks) > 1 and all(len(c.text) <= 100 for c in chunks)
    assert [c.metadata["part"] for c in chunks] == list(range(1, len(chunks) + 1))
    assert all(c.metadata["title"] == "T0" for c in chunks)


def test_target_model_page_markers_and_system_prompt(monkeypatch):
    monkeypatch.setenv("AI_CHUNK_TARGET", "External")
    monkeypatch.setenv("AI_CHUNK_MODEL", "gpt-4.1-mini")
    ai = FakeEmbedRouter(answer=units("Setup. Take 17"))
    chunker = RulebookChunker(ai)
    chunker.chunk("Rules", sections(PAGE_1, PAGE_2))
    request, target = ai.chat_calls[0]
    assert (target, request.model, chunker.used_model) == ("external", "gpt-4.1-mini", "gpt-4.1-mini")
    content = request.messages[0].content
    assert "[[page 1]]\nSetup." in content and "[[page 2]]\nLoans." in content
    assert "Return ONLY JSON" in request.system


def test_empty_sections_give_no_chunks_and_no_call():
    ai = FakeEmbedRouter()
    assert RulebookChunker(ai).chunk("Rules", sections("", "   ")) == []
    assert ai.chat_calls == []
