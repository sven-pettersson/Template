"""app.answering: prompt with numbered sources and the chat call (no database, no real AI)."""

import pytest

pytest.importorskip("sqlalchemy")

import app.answering as answering  # noqa: E402
from app.ai import ProviderError  # noqa: E402
from app.answering import ANSWER_MAX_TOKENS, NO_SOURCES_ANSWER, SYSTEM_PROMPT, answer_question, build_prompt  # noqa: E402
from app.schemas import DocumentSearchHit  # noqa: E402
from embedding_fakes import FakeEmbedRouter  # noqa: E402


def hit(chunk_id, title, label, text):
    return DocumentSearchHit(chunk_id=chunk_id, document_id=chunk_id, document_title=title, section_id=1,
                             section_label=label, metadata={}, text=text, distance=0.1, score=0.9, rank=0.03)


class FakeSession:
    def __init__(self):
        self.commits = 0

    def commit(self):
        self.commits += 1


HITS = [hit(1, "Rules", "Page 3", "Rule 4: no running."), hit(2, "Notes", None, "Shoes are required.")]


@pytest.fixture
def found(monkeypatch):
    """Replace the database search; records its arguments."""
    calls = []

    def fake_search(db, ai, query, limit, document_ids, target, model, mode):
        calls.append((query, limit, document_ids, target, model, mode))
        return list(found.hits)

    found.hits = HITS
    found.calls = calls
    monkeypatch.setattr(answering, "search_chunks", fake_search)
    return found


def test_prompt_numbers_the_sources_and_ends_with_the_question():
    assert build_prompt("May I run?", HITS) == (
        "Sources:\n\n"
        "[1] Rules, Page 3\nRule 4: no running.\n\n"
        "[2] Notes\nShoes are required.\n\n"
        "Question: May I run?"
    )


def test_answer_uses_the_hits_as_sources(found):
    ai = FakeEmbedRouter(answer="No, see [1].")
    db = FakeSession()
    result = answer_question(db, ai, "May I run?", limit=3, document_ids=[1, 2],
                             embed_target="local", embed_model="nomic")
    assert found.calls == [("May I run?", 3, [1, 2], "local", "nomic", "hybrid")]
    assert db.commits == 1  # the read transaction ends before the (slow) chat call
    assert (result.answer, result.sources, result.model, result.target) == (
        "No, see [1].", HITS, "fake-chat", "external")
    (request, target), = ai.chat_calls
    assert target is None  # default chat target
    assert request.system == SYSTEM_PROMPT
    assert request.max_tokens == ANSWER_MAX_TOKENS
    assert [(m.role, m.content) for m in request.messages] == [("user", build_prompt("May I run?", HITS))]


def test_chat_target_and_model_are_passed_on(found):
    ai = FakeEmbedRouter()
    result = answer_question(FakeSession(), ai, "q", target="local", model="llama3.2")
    request, target = ai.chat_calls[0]
    assert (target, request.model) == ("local", "llama3.2")
    assert (result.target, result.model) == ("local", "llama3.2")


def test_no_hits_gives_a_fixed_answer_without_chat(found):
    found.hits = []
    ai = FakeEmbedRouter()
    result = answer_question(FakeSession(), ai, "q")
    assert (result.answer, result.sources, result.model, result.target) == (NO_SOURCES_ANSWER, [], None, None)
    assert ai.chat_calls == []


def test_chat_errors_are_raised(found):
    with pytest.raises(ProviderError):
        answer_question(FakeSession(), FakeEmbedRouter(chat_error=ProviderError("down")), "q")
