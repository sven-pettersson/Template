"""/api/documents – upload, store, list, read and delete documents."""

import hashlib

import pytest
from sqlalchemy import select

from app.models import Document, DocumentSection
from pdf_samples import make_encrypted_pdf, make_pdf


def upload(client, data: bytes, filename: str = "doc.pdf", content_type: str = "application/pdf", **kwargs):
    return client.post("/api/documents", files={"file": (filename, data, content_type)}, **kwargs)


def test_upload_pdf_stores_document_and_sections(db_client, db_session):
    data = make_pdf(["First page", "Second page"], title="Handbook")
    response = upload(db_client, data, filename="handbook.pdf")
    assert response.status_code == 201
    body = response.json()
    assert body["source_type"] == "pdf"
    assert body["title"] == "Handbook"
    assert body["filename"] == "handbook.pdf"
    assert body["size_bytes"] == len(data)
    assert body["sha256"] == hashlib.sha256(data).hexdigest()
    assert body["metadata"]["page_count"] == 2
    assert body["section_count"] == 2
    assert body["created_by"] is None
    assert [(s["position"], s["kind"], s["label"], s["text"], s["metadata"], s["char_count"])
            for s in body["sections"]] == [
        (0, "page", "Page 1", "First page", {"page": 1}, 10),
        (1, "page", "Page 2", "Second page", {"page": 2}, 11),
    ]
    # Really stored, with JSONB metadata.
    stored = db_session.scalar(select(Document).where(Document.id == body["id"]))
    assert stored.meta["page_count"] == 2
    assert len(db_session.scalars(select(DocumentSection)).all()) == 2


def test_upload_markdown(db_client):
    body = upload(db_client, b"# Notes\n\nSome text", filename="notes.md", content_type="text/markdown").json()
    assert body["source_type"] == "markdown"
    assert body["title"] == "notes"
    assert [s["kind"] for s in body["sections"]] == ["body"]


def test_list_is_newest_first_with_counts_and_without_text(db_client):
    first = upload(db_client, make_pdf(["a", "b", "c"]), filename="first.pdf").json()
    second = upload(db_client, b"hello", filename="second.txt", content_type="text/plain").json()
    listing = db_client.get("/api/documents").json()
    assert [d["id"] for d in listing] == [second["id"], first["id"]]
    assert [d["section_count"] for d in listing] == [1, 3]
    assert all("sections" not in d for d in listing)


def test_get_returns_sections_in_order(db_client):
    created = upload(db_client, make_pdf(["one", "two", "three"])).json()
    body = db_client.get(f"/api/documents/{created['id']}").json()
    assert [s["text"] for s in body["sections"]] == ["one", "two", "three"]
    assert body["section_count"] == 3


def test_same_file_twice_gives_409_with_id(db_client):
    data = make_pdf(["dup"])
    created = upload(db_client, data).json()
    response = upload(db_client, data, filename="other-name.pdf")
    assert response.status_code == 409
    assert str(created["id"]) in response.json()["detail"]


def test_delete_removes_document_and_sections(db_client, db_session):
    created = upload(db_client, make_pdf(["x", "y"])).json()
    assert db_client.delete(f"/api/documents/{created['id']}").status_code == 204
    assert db_client.get(f"/api/documents/{created['id']}").status_code == 404
    assert db_session.scalars(select(DocumentSection)).all() == []


@pytest.mark.parametrize("method", ["get", "delete"])
def test_unknown_id_gives_404(db_client, method):
    assert getattr(db_client, method)("/api/documents/999999").status_code == 404


@pytest.mark.parametrize(
    ("data", "filename", "content_type", "status"),
    [
        (b"\x89PNG\r\n\x1a\n\x00", "image.png", "image/png", 415),
        (b"%PDF-1.4\ngarbage", "broken.pdf", "application/pdf", 422),
        (b"", "empty.pdf", "application/pdf", 400),
    ],
    ids=["png", "broken-pdf", "empty"],
)
def test_rejected_uploads_are_not_stored(db_client, db_session, data, filename, content_type, status):
    assert upload(db_client, data, filename, content_type).status_code == status
    assert db_session.scalars(select(Document)).all() == []


def test_encrypted_pdf_gives_422(db_client):
    assert upload(db_client, make_encrypted_pdf(["secret"])).status_code == 422


def test_too_large_gives_413(db_client, monkeypatch):
    monkeypatch.setenv("PDF_MAX_MB", "1")
    assert upload(db_client, make_pdf(["x"]) + b"%" * (1024 * 1024)).status_code == 413


def test_text_with_nul_in_pdf_is_cleaned(db_client):
    body = upload(db_client, make_pdf(["a\x00b"])).json()
    assert "\x00" not in body["sections"][0]["text"]


def test_created_by_is_set_and_token_required_when_auth_is_on(db_client, make_user, login, auth_on):
    assert upload(db_client, make_pdf(["x"])).status_code == 401
    assert db_client.get("/api/documents").status_code == 401
    user = make_user("a@example.com")
    headers = login("a@example.com")
    body = upload(db_client, make_pdf(["x"]), headers=headers).json()
    assert body["created_by"] == user.id
    assert len(db_client.get("/api/documents", headers=headers).json()) == 1
