"""POST /api/pdf/extract – upload a PDF and get its text.

The router is protected by require_login, which reads the feature switches
from the database, so these tests use db_client (skipped without a database).
"""

import pytest

from pdf_samples import make_encrypted_pdf, make_pdf


def upload(client, data: bytes, filename: str = "doc.pdf", content_type: str = "application/pdf", **kwargs):
    return client.post("/api/pdf/extract", files={"file": (filename, data, content_type)}, **kwargs)


def test_extracts_text_per_page(db_client):
    response = upload(db_client, make_pdf(["Hello", "World"]), filename="report.pdf")
    assert response.status_code == 200
    assert response.json() == {
        "filename": "report.pdf",
        "page_count": 2,
        "pages": ["Hello", "World"],
        "text": "Hello\n\nWorld",
        "has_text": True,
    }


def test_pdf_without_text(db_client):
    body = upload(db_client, make_pdf([""])).json()
    assert body["has_text"] is False
    assert body["pages"] == [""]


def test_content_type_is_not_trusted(db_client):
    # A real PDF sent as octet-stream still works; the check is on the content.
    response = upload(db_client, make_pdf(["Hi"]), content_type="application/octet-stream")
    assert response.status_code == 200


def test_text_file_gives_415(db_client):
    response = upload(db_client, b"just text", filename="notes.txt", content_type="text/plain")
    assert response.status_code == 415


def test_text_file_renamed_to_pdf_gives_415(db_client):
    assert upload(db_client, b"just text").status_code == 415


def test_empty_file_gives_400(db_client):
    assert upload(db_client, b"").status_code == 400


@pytest.mark.parametrize(
    "data",
    [b"%PDF-1.4\ngarbage", make_encrypted_pdf(["Secret"])],
    ids=["broken", "encrypted"],
)
def test_unreadable_pdf_gives_422(db_client, data):
    response = upload(db_client, data)
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)


def test_missing_file_gives_422(db_client):
    assert db_client.post("/api/pdf/extract").status_code == 422


def test_too_large_file_gives_413(db_client, monkeypatch):
    monkeypatch.setenv("PDF_MAX_MB", "1")
    data = make_pdf(["x"]) + b"%" + b"0" * (1024 * 1024)
    assert upload(db_client, data).status_code == 413


def test_file_at_the_limit_is_accepted(db_client, monkeypatch):
    monkeypatch.setenv("PDF_MAX_MB", "1")
    pdf = make_pdf(["Fits"])
    # Pad with a PDF comment after %%EOF up to exactly 1 MB.
    data = pdf + b"%" * (1024 * 1024 - len(pdf))
    assert len(data) == 1024 * 1024
    assert upload(db_client, data).status_code == 200


def test_requires_token_when_auth_is_on(db_client, make_user, login, auth_on):
    assert upload(db_client, make_pdf(["Hi"])).status_code == 401
    make_user("a@example.com")
    response = upload(db_client, make_pdf(["Hi"]), headers=login("a@example.com"))
    assert response.status_code == 200
