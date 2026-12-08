"""Reading uploaded files with a size limit (shared by the upload routers)."""

from fastapi import HTTPException, UploadFile, status

from app.settings import get_settings

MB = 1024 * 1024


def read_upload(file: UploadFile) -> bytes:
    """Read the whole upload. 413 above PDF_MAX_MB, 400 for an empty file.

    Synchronous (reads the spooled file directly) so the upload endpoints can
    be plain `def` and run in FastAPI's thread pool.
    """
    max_bytes = get_settings().pdf_max_mb * MB
    data = bytearray()
    while chunk := file.file.read(MB):
        data.extend(chunk)
        if len(data) > max_bytes:
            raise HTTPException(
                status.HTTP_413_CONTENT_TOO_LARGE, f"The file is larger than {max_bytes // MB} MB"
            )
    if not data:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The file is empty")
    return bytes(data)
