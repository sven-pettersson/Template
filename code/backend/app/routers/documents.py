"""Upload documents (PDF, text, Markdown) and store them as document + sections."""

import hashlib

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.auth import require_login
from app.db import get_db
from app.extractors import UnsupportedTypeError, extract
from app.models import Document, DocumentSection, User
from app.pdf import EncryptedPdfError, InvalidPdfError
from app.schemas import DocumentRead, DocumentSummary
from app.uploads import read_upload

router = APIRouter(prefix="/api/documents", tags=["documents"])


def _read(document: Document) -> DocumentRead:
    result = DocumentRead.model_validate(document)
    result.section_count = len(document.sections)
    return result


@router.post("", response_model=DocumentRead, status_code=201)
async def upload_document(
    file: UploadFile = File(description="PDF, .txt or .md file"),
    db: Session = Depends(get_db),
    user: User | None = Depends(require_login),
):
    """Extract the text and store the document with one section per page/part."""
    data = await read_upload(file)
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
    return _read(document)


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
    result = []
    for document, count in rows:
        summary = DocumentSummary.model_validate(document)
        summary.section_count = count
        result.append(summary)
    return result


@router.get("/{document_id}", response_model=DocumentRead)
def get_document(document_id: int, db: Session = Depends(get_db)):
    document = db.scalar(
        select(Document).where(Document.id == document_id).options(selectinload(Document.sections))
    )
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return _read(document)


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: int, db: Session = Depends(get_db)):
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    db.delete(document)
    db.commit()
    return Response(status_code=204)
