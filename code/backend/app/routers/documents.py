"""Upload documents (PDF, text, Markdown), store them as document + sections +
chunks with embeddings, search them semantically (pgvector) and answer
questions from them (RAG)."""

import hashlib
import logging

from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.ai import (
    AIError,
    AIRouter,
    CapabilityNotSupportedError,
    TargetNotConfiguredError,
    UnknownTargetError,
    get_ai_router,
)
from app.answering import answer_question
from app.auth import require_login
from app.db import get_db
from app.extractors import UnsupportedTypeError, extract
from app.indexing import EmbeddingMismatchError, index_document
from app.models import Document, DocumentChunk, DocumentSection, User
from app.pdf import EncryptedPdfError, InvalidPdfError
from app.retrieval import search_chunks
from app.schemas import (
    DocumentAnswer,
    DocumentAskRequest,
    DocumentRead,
    DocumentSearchHit,
    DocumentSearchRequest,
    DocumentSummary,
    IndexRead,
)
from app.uploads import read_upload

router = APIRouter(prefix="/api/documents", tags=["documents"])
log = logging.getLogger(__name__)


def _ai_http_error(error: AIError) -> HTTPException:
    """422 for a bad choice of target/model, 503 if not configured, 502 otherwise."""
    if isinstance(error, (UnknownTargetError, CapabilityNotSupportedError, EmbeddingMismatchError)):
        return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
    if isinstance(error, TargetNotConfiguredError):
        return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(error))
    log.warning("AI call failed: %s", error, exc_info=error.__cause__)
    return HTTPException(status.HTTP_502_BAD_GATEWAY, str(error))


def _chunk_counts(db: Session, document_ids: list[int]) -> dict[int, tuple[int, int]]:
    """{document_id: (chunks, chunks with an embedding)}."""
    if not document_ids:
        return {}
    rows = db.execute(
        select(DocumentChunk.document_id, func.count(), func.count(DocumentChunk.embedding))
        .where(DocumentChunk.document_id.in_(document_ids))
        .group_by(DocumentChunk.document_id)
    ).all()
    return {document_id: (chunks, embedded) for document_id, chunks, embedded in rows}


def _read(db: Session, document: Document) -> DocumentRead:
    result = DocumentRead.model_validate(document)
    result.section_count = len(document.sections)
    result.chunk_count, result.embedded_count = _chunk_counts(db, [document.id]).get(document.id, (0, 0))
    return result


def _load(db: Session, document_id: int) -> Document:
    document = db.scalar(
        select(Document).where(Document.id == document_id).options(selectinload(Document.sections))
    )
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return document


# Plain `def` endpoints: FastAPI runs them in a thread pool, so PDF parsing and
# waiting for the embedding model do not block other requests.
@router.post("", response_model=DocumentRead, status_code=201)
def upload_document(
    file: UploadFile = File(description="PDF, .txt or .md file"),
    db: Session = Depends(get_db),
    user: User | None = Depends(require_login),
    ai: AIRouter = Depends(get_ai_router),
):
    """Extract the text, store the document with one section per page/part,
    then chunk the sections and embed the chunks (AI_EMBED_TARGET)."""
    data = read_upload(file)
    sha256 = hashlib.sha256(data).hexdigest()
    existing = db.scalar(select(Document.id).where(Document.sha256 == sha256))
    if existing is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"This file is already stored as document {existing}"
        )
    try:
        extracted = extract(file.filename, file.content_type, data)
    except UnsupportedTypeError as error:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(error)) from error
    except (EncryptedPdfError, InvalidPdfError) as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error

    document = Document(
        source_type=extracted.source_type,
        title=extracted.title[:500],
        filename=(file.filename or None) and file.filename[:500],
        mime_type=extracted.mime_type,
        size_bytes=len(data),
        sha256=sha256,
        meta=extracted.metadata,
        created_by=user.id if user else None,
        sections=[
            DocumentSection(
                position=position,
                kind=section.kind,
                label=section.label,
                text=section.text,
                meta=section.metadata,
                char_count=len(section.text),
            )
            for position, section in enumerate(extracted.sections)
        ],
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    indexed = index_document(db, document, ai)
    result = _read(db, document)
    result.embedding_error = indexed.error
    return result


@router.post("/search", response_model=list[DocumentSearchHit])
def search_documents(
    payload: DocumentSearchRequest,
    db: Session = Depends(get_db),
    ai: AIRouter = Depends(get_ai_router),
):
    """Embed the query and return the closest chunks (cosine distance in pgvector).

    Only chunks embedded by the same model as the query are compared.
    """
    try:
        return search_chunks(
            db, ai, payload.query, payload.limit, payload.document_ids, payload.target, payload.model,
            payload.mode,
        )
    except AIError as error:
        raise _ai_http_error(error) from error


@router.post("/ask", response_model=DocumentAnswer)
def ask_documents(
    payload: DocumentAskRequest,
    db: Session = Depends(get_db),
    ai: AIRouter = Depends(get_ai_router),
):
    """Answer a question from the documents (RAG): search the closest chunks,
    give them to the chat model as numbered sources, and return the answer
    with the sources. [1] in the answer is sources[0]."""
    try:
        result = answer_question(
            db, ai, payload.question, payload.limit, payload.document_ids,
            target=payload.target, model=payload.model,
            embed_target=payload.embed_target, embed_model=payload.embed_model,
            search_mode=payload.search_mode,
        )
    except AIError as error:
        raise _ai_http_error(error) from error
    return DocumentAnswer(
        answer=result.answer, sources=result.sources, model=result.model, target=result.target
    )


@router.post("/{document_id}/index", response_model=IndexRead)
def reindex_document(
    document_id: int,
    chunking: Literal["fixed", "rulebook"] = Query(
        "fixed",
        description="fixed: by length (free). rulebook: an AI model (AI_CHUNK_TARGET) splits the "
        "text into rules/topics with title and summary. Sends the text to that model and costs money.",
    ),
    db: Session = Depends(get_db),
    ai: AIRouter = Depends(get_ai_router),
):
    """Chunk the document again and embed the chunks, e.g. after changing model,
    when the embedding model was not reachable during upload, or to use AI chunking."""
    result = index_document(db, _load(db, document_id), ai, chunking)
    return IndexRead(
        document_id=document_id,
        chunk_count=result.chunk_count,
        embedded_count=result.embedded_count,
        embedding_model=result.embedding_model,
        embedding_error=result.error,
        chunking=result.chunking,
        chunking_model=result.chunking_model,
        chunking_warning=result.chunking_warning,
    )


@router.get("", response_model=list[DocumentSummary])
def list_documents(db: Session = Depends(get_db)):
    """All documents, newest first, without their text."""
    counts = (
        select(DocumentSection.document_id, func.count().label("n"))
        .group_by(DocumentSection.document_id)
        .subquery()
    )
    rows = db.execute(
        select(Document, func.coalesce(counts.c.n, 0))
        .outerjoin(counts, counts.c.document_id == Document.id)
        .order_by(Document.created_at.desc(), Document.id.desc())
    ).all()
    chunk_counts = _chunk_counts(db, [document.id for document, _ in rows])
    result = []
    for document, count in rows:
        summary = DocumentSummary.model_validate(document)
        summary.section_count = count
        summary.chunk_count, summary.embedded_count = chunk_counts.get(document.id, (0, 0))
        result.append(summary)
    return result


@router.get("/{document_id}", response_model=DocumentRead)
def get_document(document_id: int, db: Session = Depends(get_db)):
    return _read(db, _load(db, document_id))


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: int, db: Session = Depends(get_db)):
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    db.delete(document)
    db.commit()
    return Response(status_code=204)
