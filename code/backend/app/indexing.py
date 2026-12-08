"""Chunk a document's sections and store embeddings in document_chunks."""

import logging
from dataclasses import dataclass

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.ai import AIError, AIRouter
from app.chunking import chunk_sections
from app.db import DOCUMENT_EMBEDDING_DIM
from app.models import Document, DocumentChunk
from app.settings import get_chunk_settings

EMBED_BATCH_SIZE = 32
log = logging.getLogger(__name__)


class EmbeddingMismatchError(AIError):
    """The embedding model's output does not fit document_chunks.embedding."""


@dataclass(frozen=True)
class IndexResult:
    chunk_count: int
    embedded_count: int
    embedding_model: str | None = None
    error: str | None = None  # set when embedding failed; the chunks are still stored


def check_dimensions(model: str, dimensions: int) -> None:
    if dimensions != DOCUMENT_EMBEDDING_DIM:
        raise EmbeddingMismatchError(
            f"Embedding model {model!r} gives {dimensions} dimensions but "
            f"DOCUMENT_EMBEDDING_DIM is {DOCUMENT_EMBEDDING_DIM}. Set DOCUMENT_EMBEDDING_DIM="
            f"{dimensions} and recreate document_chunks (see docs/ai.md)."
        )


def _embed(chunks: list[DocumentChunk], ai: AIRouter) -> str | None:
    """Embed the chunks in batches. Returns the model name."""
    model = None
    for first in range(0, len(chunks), EMBED_BATCH_SIZE):
        batch = chunks[first:first + EMBED_BATCH_SIZE]
        result = ai.embed([chunk.text for chunk in batch])
        if len(result.vectors) != len(batch):
            raise EmbeddingMismatchError(
                f"Embedding model {result.model!r} returned {len(result.vectors)} vectors for {len(batch)} texts"
            )
        check_dimensions(result.model, result.dimensions)
        for chunk, vector in zip(batch, result.vectors):
            chunk.embedding = vector
            chunk.embedding_model = result.model
        model = result.model
    return model


def index_document(db: Session, document: Document, ai: AIRouter) -> IndexResult:
    """Replace the document's chunks and embed them with AI_EMBED_TARGET.

    If embedding fails (model not reachable, wrong size ...) the chunks are
    stored without embeddings and the error is returned, so the upload itself
    still succeeds and the document can be indexed again later.
    """
    settings = get_chunk_settings()
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
    pieces = chunk_sections(document.sections, settings.size, settings.overlap)
    chunks = [
        DocumentChunk(
            document_id=document.id,
            section_id=piece.section_id,
            position=position,
            text=piece.text,
            char_count=len(piece.text),
            char_start=piece.start,
            char_end=piece.end,
            meta=piece.metadata,
        )
        for position, piece in enumerate(pieces)
    ]

    model, error = None, None
    try:
        model = _embed(chunks, ai)
    except AIError as exc:
        log.warning("Embedding document %s failed: %s", document.id, exc)
        error = str(exc)
        for chunk in chunks:
            chunk.embedding, chunk.embedding_model = None, None

    db.add_all(chunks)
    db.commit()
    embedded = 0 if error else len(chunks)
    return IndexResult(len(chunks), embedded, model, error)
