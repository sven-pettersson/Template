"""app.indexing: chunks and embeddings in document_chunks (needs PostgreSQL)."""

import pytest

pytest.importorskip("sqlalchemy")

from sqlalchemy import func, select  # noqa: E402

from app.ai import ProviderError  # noqa: E402
from app.indexing import EMBED_BATCH_SIZE, index_document  # noqa: E402
from app.models import Document, DocumentChunk, DocumentSection  # noqa: E402
from embedding_fakes import FakeEmbedRouter, fake_vector  # noqa: E402
from test_ai_chunking import units  # noqa: E402


def make_document(db, texts, sha="a" * 64):
    document = Document(
        source_type="pdf", title="Doc", mime_type="application/pdf", size_bytes=1, sha256=sha, meta={},
        sections=[
            DocumentSection(position=i, kind="page", label=f"Page {i + 1}", text=t, meta={"page": i + 1},
                            char_count=len(t))
            for i, t in enumerate(texts)
        ],
    )
    db.add(document)
    db.commit()
    return document


def chunks_of(db, document):
    return db.scalars(
        select(DocumentChunk).where(DocumentChunk.document_id == document.id).order_by(DocumentChunk.position)
    ).all()


def test_chunks_and_embeddings_are_stored(db_session):
    document = make_document(db_session, ["About an apple.", "", "A fast car."])
    result = index_document(db_session, document, FakeEmbedRouter())
    assert (result.chunk_count, result.embedded_count, result.embedding_model, result.error) == (
        2, 2, "fake-embed", None)
    chunks = chunks_of(db_session, document)
    assert [(c.position, c.text, c.meta, c.char_count, c.char_start, c.char_end) for c in chunks] == [
        (0, "About an apple.", {"page": 1}, 15, 0, 15),
        (1, "A fast car.", {"page": 3}, 11, 0, 11),
    ]
    assert [c.section_id for c in chunks] == [document.sections[0].id, document.sections[2].id]
    assert list(chunks[0].embedding) == pytest.approx(fake_vector("apple"))
    assert all(c.embedding_model == "fake-embed" for c in chunks)


def test_long_section_is_split_with_chunk_settings(db_session, monkeypatch):
    monkeypatch.setenv("CHUNK_SIZE", "100")
    monkeypatch.setenv("CHUNK_OVERLAP", "0")
    document = make_document(db_session, ["word " * 100])
    result = index_document(db_session, document, FakeEmbedRouter())
    assert result.chunk_count == 5
    assert all(c.char_count <= 100 for c in chunks_of(db_session, document))


def test_embeds_in_batches(db_session, monkeypatch):
    monkeypatch.setenv("CHUNK_SIZE", "100")
    monkeypatch.setenv("CHUNK_OVERLAP", "0")
    document = make_document(db_session, ["word " * 20 * (EMBED_BATCH_SIZE + 5)])
    ai = FakeEmbedRouter()
    result = index_document(db_session, document, ai)
    assert result.embedded_count == result.chunk_count > EMBED_BATCH_SIZE
    assert [len(texts) for texts, _, _ in ai.calls] == [EMBED_BATCH_SIZE, result.chunk_count - EMBED_BATCH_SIZE]


def test_reindexing_replaces_old_chunks(db_session):
    document = make_document(db_session, ["apple", "car"])
    index_document(db_session, document, FakeEmbedRouter(model="old"))
    result = index_document(db_session, document, FakeEmbedRouter(model="new"))
    assert result.chunk_count == 2
    assert [c.embedding_model for c in chunks_of(db_session, document)] == ["new", "new"]


def test_ai_error_keeps_chunks_without_embeddings(db_session):
    document = make_document(db_session, ["apple", "car"])
    result = index_document(db_session, document, FakeEmbedRouter(error=ProviderError("Could not reach ollama")))
    assert (result.chunk_count, result.embedded_count, result.error) == (2, 0, "Could not reach ollama")
    assert all(c.embedding is None and c.embedding_model is None for c in chunks_of(db_session, document))


def test_wrong_dimension_gives_a_clear_error(db_session):
    document = make_document(db_session, ["apple"])
    result = index_document(db_session, document, FakeEmbedRouter(model="big", dim=1536))
    assert result.embedded_count == 0
    assert "'big' gives 1536 dimensions" in result.error
    assert "DOCUMENT_EMBEDDING_DIM" in result.error


def test_wrong_number_of_vectors_is_an_error(db_session):
    document = make_document(db_session, ["apple"])
    result = index_document(db_session, document, FakeEmbedRouter(vectors_per_text=2))
    assert result.embedded_count == 0 and "2 vectors for 1 texts" in result.error


def test_document_without_text_gives_no_chunks(db_session):
    document = make_document(db_session, ["", "  "])
    ai = FakeEmbedRouter()
    assert index_document(db_session, document, ai).chunk_count == 0
    assert ai.calls == []


def test_deleting_the_document_deletes_its_chunks(db_session):
    document = make_document(db_session, ["apple", "car"])
    index_document(db_session, document, FakeEmbedRouter())
    db_session.delete(document)
    db_session.commit()
    assert db_session.scalar(select(func.count()).select_from(DocumentChunk)) == 0


def test_embeds_prefix_and_context_but_stores_only_the_text(db_session):
    document = make_document(db_session, ["About an apple."])
    ai = FakeEmbedRouter(model="nomic-embed-text")
    index_document(db_session, document, ai)
    assert ai.calls[0][0] == ["search_document: Doc – Page 1\n\nAbout an apple."]
    (chunk,) = chunks_of(db_session, document)
    assert (chunk.text, chunk.context) == ("About an apple.", "Doc – Page 1")


def test_fixed_strategy_is_saved_on_the_document(db_session):
    document = make_document(db_session, ["About an apple."])
    result = index_document(db_session, document, FakeEmbedRouter())
    assert (result.chunking, result.chunking_model, result.chunking_warning) == ("fixed", None, None)
    db_session.refresh(document)
    assert document.meta["chunking"] == {"strategy": "fixed", "model": None, "warning": None}


def test_rulebook_strategy_uses_the_ai_units(db_session):
    document = make_document(db_session, ["Setup. Take 17 coins.", "Loans. Take 30 coins."])
    ai = FakeEmbedRouter(answer=units("Setup. Take 17", "Loans. Take 30"))
    result = index_document(db_session, document, ai, "rulebook")
    assert (result.chunking, result.chunking_model, result.chunking_warning) == ("rulebook", "fake-chat", None)
    chunks = chunks_of(db_session, document)
    assert [c.text for c in chunks] == ["Setup. Take 17 coins.", "Loans. Take 30 coins."]
    assert chunks[1].meta["title"] == "T1" and chunks[1].meta["pages"] == [2]
    assert chunks[1].context.startswith("Doc – Page 2\nT1\nAbout Loans. Take 30")
    assert all(c.embedding is not None for c in chunks)
    db_session.refresh(document)
    assert document.meta["chunking"]["strategy"] == "rulebook"


def test_rulebook_falls_back_to_fixed_when_the_ai_answer_is_unusable(db_session):
    document = make_document(db_session, ["About an apple."])
    result = index_document(db_session, document, FakeEmbedRouter(answer="no json"), "rulebook")
    assert result.chunking == "fixed"
    assert result.chunking_warning.startswith("AI chunking failed, fixed chunking used instead")
    assert result.embedded_count == 1


def test_unknown_strategy_is_refused(db_session):
    document = make_document(db_session, ["About an apple."])
    with pytest.raises(ValueError):
        index_document(db_session, document, FakeEmbedRouter(), "magic")
