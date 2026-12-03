"""Upload a PDF and get its text back. Nothing is stored (see /api/documents)."""

from fastapi import APIRouter, File, HTTPException, UploadFile, status

from app.pdf import EncryptedPdfError, InvalidPdfError, NotAPdfError, extract_text
from app.schemas import PdfTextRead
from app.uploads import read_upload

router = APIRouter(prefix="/api/pdf", tags=["pdf"])


@router.post("/extract", response_model=PdfTextRead)
async def extract(file: UploadFile = File(description="The PDF file")):
    """Return the text of every page in the uploaded PDF."""
    data = await read_upload(file)
    try:
        result = extract_text(data)
    except NotAPdfError as error:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(error)) from error
    except (EncryptedPdfError, InvalidPdfError) as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    return PdfTextRead(
        filename=file.filename or "",
        page_count=result.page_count,
        pages=result.pages,
        text=result.text,
        has_text=result.has_text,
    )
