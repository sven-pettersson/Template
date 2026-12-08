"""Search over document_chunks, in SQL: vector (pgvector cosine distance), full
text (PostgreSQL tsvector) or hybrid (both, merged with Reciprocal Rank Fusion)."""

import re
from typing import Literal

from sqlalchemy import and_, func, literal, select, union_all
from sqlalchemy.orm import Session

from app.ai import AIRouter
from app.embedtext import query_text
from app.indexing import check_dimensions
from app.models import Document, DocumentChunk, DocumentSection
from app.schemas import DocumentSearchHit

SearchMode = Literal["vector", "text", "hybrid"]
CANDIDATES = 50  # hits taken from each list before fusing
RRF_K = 60  # standard RRF constant: score = sum of 1 / (RRF_K + rank)
TEXT_SEARCH_CONFIG = "english"  # must match SEARCH_VECTOR_SQL in models.py


def text_query(query: str) -> str:
    """An OR tsquery of the words in the query. Only word characters are kept,
    so user input can never become tsquery syntax."""
    words = dict.fromkeys(w for w in re.findall(r"\w+", query.lower()) if len(w) > 1)
    return " | ".join(words)


def search_chunks(
    db: Session,
    ai: AIRouter,
    query: str,
    limit: int = 5,
    document_ids: list[int] | None = None,
    target: str | None = None,
    model: str | None = None,
    mode: SearchMode = "hybrid",
) -> list[DocumentSearchHit]:
    """The best chunks for the query, best first.

    Only chunks embedded by the same model as the query are searched, so every
    hit has a distance and score. Raises AIError if the query cannot be embedded.
    """
    embed_model = ai.embed_model(target, model)
    embedded = ai.embed([query_text(query, embed_model)], target=target, model=model)
    check_dimensions(embedded.model, embedded.dimensions)

    searchable = [DocumentChunk.embedding.is_not(None), DocumentChunk.embedding_model == embedded.model]
    if document_ids is not None:
        searchable.append(DocumentChunk.document_id.in_(document_ids))
    distance = DocumentChunk.embedding.cosine_distance(embedded.vectors[0])

    ranked = []  # (chunk id, rank) lists to fuse
    if mode in ("vector", "hybrid"):
        ranked.append(
            select(DocumentChunk.id.label("id"), func.row_number().over(order_by=distance).label("rank"))
            .where(and_(*searchable))
            .order_by(distance)
            .limit(CANDIDATES)
            .subquery("vector_hits")
        )
    words = text_query(query)
    if mode in ("text", "hybrid") and words:
        tsquery = func.to_tsquery(TEXT_SEARCH_CONFIG, words)
        text_rank = func.ts_rank_cd(DocumentChunk.search_vector, tsquery)
        ranked.append(
            select(DocumentChunk.id.label("id"), func.row_number().over(order_by=text_rank.desc()).label("rank"))
            .where(and_(*searchable), DocumentChunk.search_vector.op("@@")(tsquery))
            .order_by(text_rank.desc())
            .limit(CANDIDATES)
            .subquery("text_hits")
        )
    if not ranked:
        return []

    scores = union_all(*[
        select(hits.c.id, (literal(1.0) / (RRF_K + hits.c.rank)).label("score")) for hits in ranked
    ]).subquery("scores")
    fused = (
        select(scores.c.id, func.sum(scores.c.score).label("rrf"))
        .group_by(scores.c.id)
        .subquery("fused")
    )
    statement = (
        select(DocumentChunk, Document.title, DocumentSection.label, distance.label("distance"), fused.c.rrf)
        .join(fused, fused.c.id == DocumentChunk.id)
        .join(Document, Document.id == DocumentChunk.document_id)
        .join(DocumentSection, DocumentSection.id == DocumentChunk.section_id)
        .order_by(fused.c.rrf.desc(), distance)
        .limit(limit)
    )
    return [
        DocumentSearchHit(
            chunk_id=chunk.id,
            document_id=chunk.document_id,
            document_title=title,
            section_id=chunk.section_id,
            section_label=label,
            metadata=chunk.meta,
            context=chunk.context,
            text=chunk.text,
            distance=dist,
            score=1 - dist,
            rank=rrf,
        )
        for chunk, title, label, dist, rrf in db.execute(statement).all()
    ]
