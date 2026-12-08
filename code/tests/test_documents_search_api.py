"""/api/documents: chunking on upload, reindexing and semantic search (fake embeddings)."""

import pytest

from app.ai import ProviderError, TargetNotConfiguredError, UnknownTargetError, get_ai_router
from app.main import app
from embedding_fakes import FakeEmbedRouter
from test_ai_chunking import units


def upload(client, text: str, filename: str, **kwargs):
    return client.post("/api/documents", files={"file": (filename, text.encode(), "text/plain")}, **kwargs)


@pytest.fixture
def fake_ai(db_client):
    ai = FakeEmbedRouter()
    app.dependency_overrides[get_ai_router] = lambda: ai
    return ai


@pytest.fixture
def library(db_client, fake_ai):
    """Three small documents, one topic each."""
    return {
        topic: upload(db_client, f"This text is about {topic}.", f"{topic}.txt").json()
        for topic in ("apple", "car", "ocean")
    }


def search(client, headers=None, **body):
    return client.post("/api/documents/search", json=body, headers=headers)


def test_upload_chunks_and_embeds(db_client, fake_ai):
    body = upload(db_client, "An apple a day.", "a.txt").json()
    assert (body["chunk_count"], body["embedded_count"], body["embedding_error"]) == (1, 1, None)
    listing = db_client.get("/api/documents").json()
    assert (listing[0]["chunk_count"], listing[0]["embedded_count"]) == (1, 1)
    detail = db_client.get(f"/api/documents/{body['id']}").json()
    assert (detail["chunk_count"], detail["embedded_count"], detail["embedding_error"]) == (1, 1, None)


def test_upload_succeeds_when_embedding_fails(db_client):
    # The default test router fails every AI call as "not configured".
    response = upload(db_client, "An apple a day.", "a.txt")
    assert response.status_code == 201
    body = response.json()
    assert (body["chunk_count"], body["embedded_count"]) == (1, 0)
    assert body["embedding_error"] == "AI is disabled in tests"


def test_search_returns_the_closest_chunk_first(db_client, library):
    response = search(db_client, query="Tell me about apple pie")
    assert response.status_code == 200
    hits = response.json()
    assert hits[0]["document_id"] == library["apple"]["id"]
    assert hits[0]["document_title"] == "apple"
    assert hits[0]["text"] == "This text is about apple."
    assert hits[0]["section_label"] is None
    assert hits[0]["metadata"] == {}
    assert hits[0]["distance"] == pytest.approx(1 - hits[0]["score"])
    assert hits[0]["distance"] < hits[1]["distance"]
    assert len(hits) == 3


def test_search_hit_points_to_the_pdf_page(db_client, fake_ai):
    from pdf_samples import make_pdf

    pdf = make_pdf(["Nothing here", "The car is red"], title="Manual")
    created = db_client.post("/api/documents", files={"file": ("m.pdf", pdf, "application/pdf")}).json()
    hit = search(db_client, query="car", limit=1).json()[0]
    assert (hit["document_id"], hit["section_label"], hit["metadata"]) == (created["id"], "Page 2", {"page": 2})


def test_search_limit_and_document_filter(db_client, library):
    assert len(search(db_client, query="apple", limit=2).json()) == 2
    only_car = search(db_client, query="apple", document_ids=[library["car"]["id"]]).json()
    assert [h["document_id"] for h in only_car] == [library["car"]["id"]]
    assert search(db_client, query="apple", document_ids=[]).json() == []


def test_search_only_compares_vectors_from_the_same_model(db_client, library, fake_ai):
    assert search(db_client, query="apple", model="other-model").json() == []
    assert fake_ai.calls[-1] == (["apple"], None, "other-model")


def test_search_without_embedded_chunks_is_empty(db_client, fake_ai):
    assert search(db_client, query="apple").json() == []


@pytest.mark.parametrize(
    "body",
    [{}, {"query": ""}, {"query": "   "}, {"query": "x" * 2001}, {"query": "a", "limit": 0},
     {"query": "a", "limit": 51}, {"query": "a", "document_ids": ["x"]}, {"query": "a", "mode": "magic"}],
    ids=["missing", "empty", "blank", "too-long", "limit-0", "limit-51", "bad-ids", "bad-mode"],
)
def test_invalid_search_gives_422(db_client, fake_ai, body):
    assert search(db_client, **body).status_code == 422
    assert fake_ai.calls == []


@pytest.mark.parametrize(
    ("error", "status"),
    [(UnknownTargetError("Unknown AI target 'x'"), 422),
     (TargetNotConfiguredError("AI target 'local' is not configured"), 503),
     (ProviderError("Could not reach ollama"), 502)],
)
def test_ai_errors_map_to_status(db_client, error, status):
    app.dependency_overrides[get_ai_router] = lambda: FakeEmbedRouter(error=error)
    response = search(db_client, query="apple")
    assert response.status_code == status
    assert response.json()["detail"] == str(error)


def test_wrong_query_dimension_gives_422(db_client):
    app.dependency_overrides[get_ai_router] = lambda: FakeEmbedRouter(dim=10)
    response = search(db_client, query="apple")
    assert response.status_code == 422
    assert "DOCUMENT_EMBEDDING_DIM" in response.json()["detail"]


def test_reindex_embeds_a_document_that_failed_before(db_client):
    created = upload(db_client, "An apple a day.", "a.txt").json()  # default router: fails
    assert created["embedded_count"] == 0
    app.dependency_overrides[get_ai_router] = lambda: FakeEmbedRouter()
    response = db_client.post(f"/api/documents/{created['id']}/index")
    assert response.status_code == 200
    assert response.json() == {"document_id": created["id"], "chunk_count": 1, "embedded_count": 1,
                               "embedding_model": "fake-embed", "embedding_error": None,
                               "chunking": "fixed", "chunking_model": None, "chunking_warning": None}
    assert search(db_client, query="apple").json()[0]["document_id"] == created["id"]


def test_reindex_unknown_document_gives_404(db_client, fake_ai):
    assert db_client.post("/api/documents/999999/index").status_code == 404


def test_search_and_index_require_token_when_auth_is_on(db_client, fake_ai, make_user, login, auth_on):
    assert search(db_client, query="apple").status_code == 401
    assert db_client.post("/api/documents/1/index").status_code == 401
    make_user("a@example.com")
    assert search(db_client, query="apple", headers=login("a@example.com")).status_code == 200


def test_text_mode_finds_an_exact_word_the_vectors_miss(db_client, library):
    zebra = upload(db_client, "Zebra crossings are painted white.", "zebra.txt").json()
    hits = search(db_client, query="zebra", mode="text").json()
    assert [h["document_id"] for h in hits] == [zebra["id"]]  # only chunks that contain the word
    assert hits[0]["context"] == "zebra – " or hits[0]["context"].startswith("zebra")


def test_hybrid_ranks_the_exact_word_first_and_returns_all_candidates(db_client, library):
    zebra = upload(db_client, "Zebra crossings are painted white.", "zebra.txt").json()
    hits = search(db_client, query="zebra", mode="hybrid").json()
    assert hits[0]["document_id"] == zebra["id"]  # the vectors tie; the text match decides
    assert len(hits) == 4
    assert [h["rank"] for h in hits] == sorted((h["rank"] for h in hits), reverse=True)


def test_vector_mode_ranks_by_distance_only(db_client, library):
    hits = search(db_client, query="apple", mode="vector").json()
    assert hits[0]["document_id"] == library["apple"]["id"]
    assert [h["distance"] for h in hits] == sorted(h["distance"] for h in hits)


@pytest.mark.parametrize("query", ["apple & | ! ( ) :* <-> 'x'", "?!", "a"])
def test_query_syntax_characters_are_safe(db_client, library, query):
    for mode in ("text", "hybrid"):
        assert search(db_client, query=query, mode=mode).status_code == 200


def test_index_with_ai_chunking(db_client, fake_ai):
    created = upload(db_client, "Setup. Take 17 coins. Loans. Take 30 apple coins.", "rules.txt").json()
    fake_ai.answer = units("Setup. Take 17", "Loans. Take 30")
    response = db_client.post(f"/api/documents/{created['id']}/index?chunking=rulebook")
    assert response.status_code == 200
    body = response.json()
    assert (body["chunking"], body["chunking_model"], body["chunk_count"]) == ("rulebook", "fake-chat", 2)
    hit = search(db_client, query="apple").json()[0]
    assert hit["text"] == "Loans. Take 30 apple coins."
    assert hit["metadata"]["title"] == "T1"
    assert "About Loans. Take 30" in hit["context"]
    detail = db_client.get(f"/api/documents/{created['id']}").json()
    assert detail["metadata"]["chunking"]["strategy"] == "rulebook"


def test_index_with_unknown_chunking_gives_422(db_client, fake_ai):
    created = upload(db_client, "An apple a day.", "a.txt").json()
    assert db_client.post(f"/api/documents/{created['id']}/index?chunking=magic").status_code == 422
