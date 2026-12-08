"""SA-55 — Cited PDF versions: only indexed versions of active documents, to chat visitors."""

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.core.config import get_settings
from tests.factories import insert

PDF_V1 = b"%PDF-1.4\n% version 1\n"
PDF_V2 = b"%PDF-1.4\n% version 2\n"


@pytest.fixture
def stored(conn: Connection, catalog, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict:
    """A document whose version 1 is indexed and version 2 still waits for indexing."""
    monkeypatch.setattr(get_settings(), "documents_dir", tmp_path)
    folder = tmp_path / str(catalog["iit"])
    folder.mkdir()
    (folder / "v1.pdf").write_bytes(PDF_V1)
    (folder / "v2.pdf").write_bytes(PDF_V2)
    user = insert(conn, "users", email="source@test.tn", password_hash="x", role="admin")
    document = insert(
        conn,
        "documents",
        institution_id=catalog["iit"],
        title="Guide d'admission 2026",
        source_type="pdf",
        source_uri=f"{catalog['iit']}/v2.pdf",
        content_hash="d" * 64,
        uploaded_by=user,
        version=1,
    )
    for version, name, status in ((1, "v1.pdf", "succeeded"), (2, "v2.pdf", "pending")):
        insert(
            conn,
            "document_syncs",
            document_id=document,
            document_version=version,
            trigger_type="upload",
            status=status,
            embedding_model="bge-m3",
            source_uri=f"{catalog['iit']}/{name}",
            fragments_count=1 if status == "succeeded" else None,
        )
    return {"document": document, "folder": folder}


def url(document: uuid.UUID, version: int) -> str:
    return f"/api/v1/sources/{document}/versions/{version}/file"


def test_a_visitor_opens_the_exact_indexed_version(api: TestClient, stored) -> None:
    api.post("/api/v1/sessions")

    response = api.get(url(stored["document"], 1))

    assert response.status_code == 200
    assert response.content == PDF_V1  # the cited version, not the latest upload
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"].startswith("inline")
    assert "Guide-d-admission-2026-v1.pdf" in response.headers["content-disposition"]
    assert response.headers["x-content-type-options"] == "nosniff"


def test_a_version_not_indexed_yet_is_not_served(api: TestClient, stored) -> None:
    api.post("/api/v1/sessions")

    assert api.get(url(stored["document"], 2)).status_code == 404
    assert api.get(url(stored["document"], 9)).status_code == 404
    assert api.get(url(uuid.uuid4(), 1)).status_code == 404


def test_an_archived_document_is_not_served(api: TestClient, conn: Connection, stored) -> None:
    conn.execute(
        text("UPDATE documents SET status = 'archived' WHERE id = :d"), {"d": stored["document"]}
    )
    api.post("/api/v1/sessions")

    assert api.get(url(stored["document"], 1)).status_code == 404


def test_a_path_outside_the_storage_folder_is_never_served(
    api: TestClient, conn: Connection, stored
) -> None:
    conn.execute(
        text("UPDATE document_syncs SET source_uri = '../../secret.pdf' WHERE document_id = :d"),
        {"d": stored["document"]},
    )
    api.post("/api/v1/sessions")

    assert api.get(url(stored["document"], 1)).status_code == 404


def test_files_require_a_chat_session(api: TestClient, stored) -> None:
    assert api.get(url(stored["document"], 1)).status_code == 401
