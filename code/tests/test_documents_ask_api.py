"""POST /api/documents/ask: RAG answer with sources (fake embeddings and chat)."""

import pytest

from app.ai import ProviderError, TargetNotConfiguredError, UnknownTargetError, get_ai_router
from app.answering import NO_SOURCES_ANSWER
from app.main import app
from embedding_fakes import FakeEmbedRouter


def upload(client, text: str, filename: str):
    return client.post("/api/documents", files={"file": (filename, text.encode(), "text/plain")}).json()


def ask(client, headers=None, **body):
    return client.post("/api/documents/ask", json=body, headers=headers)


@pytest.fixture
def fake_ai(db_client):
    ai = FakeEmbedRouter()
    app.dependency_overrides[get_ai_router] = lambda: ai
    return ai


@pytest.fixture
def library(db_client, fake_ai):
    return {topic: upload(db_client, f"This text is about {topic}.", f"{topic}.txt") for topic in ("apple", "car")}


def test_ask_returns_the_answer_and_the_sources_best_first(db_client, library, fake_ai):
    response = ask(db_client, question="What about apple?", limit=2)
    assert response.status_code == 200
    body = response.json()
    assert (body["answer"], body["model"], body["target"]) == ("Apples are fruit [1].", "fake-chat", "external")
    assert [s["document_id"] for s in body["sources"]] == [library["apple"]["id"], library["car"]["id"]]
    assert body["sources"][0]["text"] == "This text is about apple."
    (request, target), = fake_ai.chat_calls
    assert target is None
    assert "[1] apple\nThis text is about apple." in request.messages[0].content
    assert request.messages[0].content.endswith("Question: What about apple?")


def test_ask_passes_targets_and_filters(db_client, library, fake_ai):
    body = ask(db_client, question="apple", document_ids=[library["car"]["id"]], target="local",
               model="llama3.2").json()
    assert [s["document_id"] for s in body["sources"]] == [library["car"]["id"]]
    assert (body["target"], body["model"]) == ("local", "llama3.2")
    assert fake_ai.calls[-1] == (["apple"], None, None)


def test_ask_without_sources_does_not_call_chat(db_client, library, fake_ai):
    body = ask(db_client, question="apple", document_ids=[]).json()
    assert body == {"answer": NO_SOURCES_ANSWER, "sources": [], "model": None, "target": None}
    assert fake_ai.chat_calls == []


@pytest.mark.parametrize(
    "body",
    [{}, {"question": ""}, {"question": "   "}, {"question": "x" * 2001}, {"question": "a", "limit": 0},
     {"question": "a", "limit": 21}, {"question": "a", "document_ids": ["x"]}],
    ids=["missing", "empty", "blank", "too-long", "limit-0", "limit-21", "bad-ids"],
)
def test_invalid_question_gives_422(db_client, fake_ai, body):
    assert ask(db_client, **body).status_code == 422
    assert fake_ai.calls == [] and fake_ai.chat_calls == []


ERRORS = [(UnknownTargetError("Unknown AI target 'x'"), 422),
          (TargetNotConfiguredError("AI target 'external' is not configured"), 503),
          (ProviderError("Could not reach the model"), 502)]


@pytest.mark.parametrize(("error", "status"), ERRORS)
def test_chat_errors_map_to_status(db_client, library, error, status):
    app.dependency_overrides[get_ai_router] = lambda: FakeEmbedRouter(chat_error=error)
    response = ask(db_client, question="apple")
    assert response.status_code == status
    assert response.json()["detail"] == str(error)


@pytest.mark.parametrize(("error", "status"), ERRORS)
def test_embedding_errors_map_to_status(db_client, error, status):
    app.dependency_overrides[get_ai_router] = lambda: FakeEmbedRouter(error=error)
    assert ask(db_client, question="apple").status_code == status


def test_ask_requires_token_when_auth_is_on(db_client, fake_ai, make_user, login, auth_on):
    assert ask(db_client, question="apple").status_code == 401
    make_user("a@example.com")
    assert ask(db_client, question="apple", headers=login("a@example.com")).status_code == 200


def test_ask_uses_the_chosen_search_mode(db_client, library, fake_ai):
    body = ask(db_client, question="apple", search_mode="text").json()
    assert [s["document_id"] for s in body["sources"]] == [library["apple"]["id"]]
    assert ask(db_client, question="apple", search_mode="magic").status_code == 422
