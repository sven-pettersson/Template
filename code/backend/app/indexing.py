"""Chunk a document's sections and store embeddings in document_chunks.

Two chunking strategies:
- fixed: by length and natural breaks (app/chunking.py). Free and fast; used on upload.
- rulebook: an AI model chooses content units (app/ai_chunking.py). Only on request
  (POST /api/documents/{id}/index?chunking=rulebook); falls back to fixed on failure.

What is embedded is prefix + context + text (app/embedtext.py); `text` is stored as is.
"""

import logging
from dataclasses import dataclass

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.ai import AIError, AIRouter
from app.ai_chunking import RulebookChunker
from app.chunking import SectionChunk, chunk_sections
from app.db import DOCUMENT_EMBEDDING_DIM
from app.embedtext import document_text
from app.models import Document, DocumentChunk
from app.settings import get_chunk_settings

EMBED_BATCH_SIZE = 32
CHUNKING_STRATEGIES = ("fixed", "rulebook")
log = logging.getLogger(__name__)


class EmbeddingMismatchError(AIError):
    """The embedding model's output does not fit document_chunks.embedding."""


@dataclass(frozen=True)
class IndexResult:
    chunk_count: int
    embedded_count: int
    embedding_model: str | None = None
    error: str | None = None  # set when embedding failed; the chunks are still stored
    chunking: str = "fixed"  # the strategy actually used
    chunking_model: str | None = None  # AI model that chose the chunks (rulebook)
    chunking_warning: str | None = None  # why AI chunking fell back to fixed


def check_dimensions(model: str, dimensions: int) -> None:
    if dimensions != DOCUMENT_EMBEDDING_DIM:
        raise EmbeddingMismatchError(
            f"Embedding model {model!r} gives {dimensions} dimensions but "
            f"DOCUMENT_EMBEDDING_DIM is {DOCUMENT_EMBEDDING_DIM}. Set DOCUMENT_EMBEDDING_DIM="
            f"{dimensions} and recreate document_chunks (see docs/ai.md)."
        )


def fixed_context(document: Document, section) -> str:
    """Document title and page: helps the vector know what a chunk belongs to."""
    return f"{document.title} – {section.label}" if section.label else document.title


def _fixed_chunks(document: Document) -> list[SectionChunk]:
    settings = get_chunk_settings()
    sections = {section.id: section for section in document.sections}
    return [
        SectionChunk(piece.section_id, piece.text, piece.start, piece.end, piece.metadata,
                     fixed_context(document, sections[piece.section_id]))
        for piece in chunk_sections(document.sections, settings.size, settings.overlap)
    ]


def _embed(chunks: list[DocumentChunk], ai: AIRouter) -> str | None:
    """Embed the chunks in batches (prefix + context + text). Returns the model name."""
    model = None
    embed_model = ai.embed_model() if chunks else None
    for first in range(0, len(chunks), EMBED_BATCH_SIZE):
        batch = chunks[first:first + EMBED_BATCH_SIZE]
        result = ai.embed([document_text(chunk.context, chunk.text, embed_model) for chunk in batch])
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


def index_document(db: Session, document: Document, ai: AIRouter, chunking: str = "fixed") -> IndexResult:
    """Replace the document's chunks and embed them with AI_EMBED_TARGET.

    If embedding fails (model not reachable, wrong size ...) the chunks are
    stored without embeddings and the error is returned, so the upload itself
    still succeeds and the document can be indexed again later. If AI chunking
    fails, fixed chunking is used and the reason is returned as a warning.
    """
    if chunking not in CHUNKING_STRATEGIES:
        raise ValueError(f"Unknown chunking strategy {chunking!r}")
    strategy, chunking_model, warning = "fixed", None, None
    if chunking == "rulebook":
        chunker = RulebookChunker(ai)
        try:
            pieces = chunker.chunk(document.title, document.sections)
            strategy, chunking_model = "rulebook", chunker.used_model
        except AIError as exc:
            log.warning("AI chunking of document %s failed, using fixed: %s", document.id, exc)
            warning = f"AI chunking failed, fixed chunking used instead: {exc}"
            pieces = _fixed_chunks(document)
    else:
        pieces = _fixed_chunks(document)

    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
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
            context=piece.context,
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

    document.meta = {**(document.meta or {}),
                     "chunking": {"strategy": strategy, "model": chunking_model, "warning": warning}}
    db.add_all(chunks)
    db.commit()
    embedded = 0 if error else len(chunks)
    return IndexResult(len(chunks), embedded, model, error, strategy, chunking_model, warning)
