"""SA-43 to SA-50 — Indexing: queue, detection, atomic publication, failures, concurrency."""

import uuid
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import Connection, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import Principal
from app.models import Document
from app.services.documents import archive_document
from app.services.embeddings import EmbeddingError, EmbeddingUnavailableError
from app.services.indexing import IndexingConfig, queue_reindex, run_pending
from tests.factories import insert
from tests.indexing_support import (
    FakeEmbedder,
    make_pdf,
    queue,
    queued_document,
    session_factory,
    store,
)

GUIDE = make_pdf(
    [
        ["1. Conditions d'admission", "Le baccalauréat scientifique est exigé."],
        ["2. Frais", "Les frais d'inscription sont publiés chaque année."],
    ]
)
GUIDE_V2 = make_pdf(
    [
        ["1. Conditions d'admission", "Le baccalauréat scientifique est exigé."],
        ["2. Frais", "Les frais d'inscription sont payables en deux tranches."],
    ]
)


@pytest.fixture
def config(tmp_path: Path) -> IndexingConfig:
    return IndexingConfig(
        documents_dir=tmp_path,
        max_pages=50,
        chunk_max_chars=400,
        chunk_overlap_chars=50,
        stale_after=timedelta(minutes=30),
    )


@pytest.fixture
def uploader(conn: Connection) -> uuid.UUID:
    return insert(conn, "users", email="indexation@test.tn", password_hash="x", role="admin")


@pytest.fixture
def guide(conn: Connection, config: IndexingConfig, catalog, uploader) -> uuid.UUID:
    return queued_document(conn, config.documents_dir, catalog["iit"], uploader, GUIDE)


def run(conn: Connection, config: IndexingConfig, embedder=None):
    return run_pending(session_factory(conn), config, embedder or FakeEmbedder())


def fragments(conn: Connection, document: uuid.UUID, current: bool = True) -> list[tuple]:
    return conn.execute(
        text(
            "SELECT document_version, position, page_number, section_title, content"
            " FROM document_fragments WHERE document_id = :d AND is_current = :c"
            " ORDER BY position"
        ),
        {"d": document, "c": current},
    ).all()


def syncs(conn: Connection, document: uuid.UUID) -> list[tuple]:
    return conn.execute(
        text(
            "SELECT document_version, status, fragments_count, error_message, embedding_model"
            " FROM document_syncs WHERE document_id = :d ORDER BY document_version, created_at"
        ),
        {"d": document},
    ).all()


def version(conn: Connection, document: uuid.UUID) -> int:
    return conn.execute(
        text("SELECT version FROM documents WHERE id = :d"), {"d": document}
    ).scalar()


def replace_file(conn: Connection, config: IndexingConfig, document: uuid.UUID, pdf: bytes) -> None:
    institution = conn.execute(
        text("SELECT institution_id FROM documents WHERE id = :d"), {"d": document}
    ).scalar()
    source_uri, digest = store(config.documents_dir, institution, pdf)
    conn.execute(
        text("UPDATE documents SET source_uri = :u, content_hash = :h WHERE id = :d"),
        {"u": source_uri, "h": digest, "d": document},
    )


def test_a_queued_pdf_is_indexed_with_its_pages_and_sections(conn, config, guide) -> None:
    outcomes = run(conn, config)

    assert outcomes["succeeded"] == 1
    assert fragments(conn, guide) == [
        (1, 0, 1, "1. Conditions d'admission", "Le baccalauréat scientifique est exigé."),
        (1, 1, 2, "2. Frais", "Les frais d'inscription sont publiés chaque année."),
    ]
    assert version(conn, guide) == 1
    assert syncs(conn, guide) == [(1, "succeeded", 2, None, "fake-bge-m3")]


def test_running_again_changes_nothing(conn, config, guide) -> None:
    run(conn, config)
    embedder = FakeEmbedder()

    assert run(conn, config, embedder)["succeeded"] == 0
    assert embedder.calls == []
    assert len(fragments(conn, guide)) == 2


def test_a_new_version_replaces_the_fragments_and_reuses_unchanged_embeddings(
    conn, config, guide
) -> None:
    run(conn, config)
    replace_file(conn, config, guide, GUIDE_V2)
    queue(conn, guide, 2, trigger="update")
    embedder = FakeEmbedder()

    run(conn, config, embedder)

    assert [row[0] for row in fragments(conn, guide)] == [2, 2]
    assert fragments(conn, guide)[1][4] == "Les frais d'inscription sont payables en deux tranches."
    assert len(fragments(conn, guide, current=False)) == 2  # kept for older citations
    assert version(conn, guide) == 2
    # Only the changed paragraph went to the model.
    assert embedder.texts == ["2. Frais\nLes frais d'inscription sont payables en deux tranches."]


def test_another_model_recomputes_every_embedding(conn, config, guide) -> None:
    run(conn, config)
    queue_reindex_session = session_factory(conn)()
    assert queue_reindex(queue_reindex_session, "bge-m3-v2") == 1
    embedder = FakeEmbedder()
    embedder.model = "bge-m3-v2"

    run(conn, config, embedder)

    assert len(embedder.texts) == 2
    assert syncs(conn, guide)[-1][:2] == (2, "succeeded")
    assert syncs(conn, guide)[-1][4] == "bge-m3-v2"


def test_a_corrupted_file_fails_and_the_previous_version_stays_searchable(
    conn, config, guide
) -> None:
    run(conn, config)
    replace_file(conn, config, guide, b"%PDF-1.4\n garbage without objects")
    queue(conn, guide, 2, trigger="update")

    assert run(conn, config)["failed"] == 1

    assert syncs(conn, guide)[-1][:2] == (2, "failed")
    assert "illisible" in syncs(conn, guide)[-1][3]
    assert [row[0] for row in fragments(conn, guide)] == [1, 1]
    assert version(conn, guide) == 1


def test_a_scanned_pdf_fails_with_a_clear_reason(conn, config, catalog, uploader) -> None:
    document = queued_document(
        conn, config.documents_dir, catalog["iit"], uploader, make_pdf([[""]])
    )

    run(conn, config)

    [(_, status, count, message, _)] = syncs(conn, document)
    assert (status, count) == ("failed", None)
    assert "OCR" in message
    assert version(conn, document) == 0


def test_a_missing_file_fails_without_stopping_the_queue(
    conn, config, guide, catalog, uploader
) -> None:
    lost = queued_document(conn, config.documents_dir, catalog["isb"], uploader, GUIDE_V2)
    conn.execute(
        text("UPDATE documents SET source_uri = 'x/absent.pdf' WHERE id = :d"), {"d": lost}
    )

    outcomes = run(conn, config)

    assert (outcomes["succeeded"], outcomes["failed"]) == (1, 1)
    assert "introuvable" in syncs(conn, lost)[0][3]


def test_an_unavailable_model_puts_the_document_back_in_the_queue(conn, config, guide) -> None:
    def down(texts):
        raise EmbeddingUnavailableError("Service d'embeddings injoignable (ConnectError)")

    down.model = "bge-m3"
    outcomes = run(conn, config, down)

    assert outcomes["retry"] == 1
    assert syncs(conn, guide) == [
        (1, "pending", None, "Service d'embeddings injoignable (ConnectError)", "bge-m3")
    ]
    assert fragments(conn, guide) == []

    assert run(conn, config)["succeeded"] == 1  # the next pass, once the model answers
    assert syncs(conn, guide)[0][1:4] == ("succeeded", 2, None)


def test_an_invalid_embedding_answer_fails_the_synchronisation(conn, config, guide) -> None:
    def broken(texts):
        raise EmbeddingError("Dimension inattendue : 1024 attendue pour « bge-m3 »")

    broken.model = "bge-m3"
    assert run(conn, config, broken)["failed"] == 1
    assert syncs(conn, guide)[0][1] == "failed"


def test_a_document_archived_during_indexing_is_not_published(conn, config, guide) -> None:
    def archive() -> None:
        conn.execute(text("UPDATE documents SET status = 'archived' WHERE id = :d"), {"d": guide})

    run(conn, config, FakeEmbedder(before=archive))

    assert syncs(conn, guide)[0][1:4] == ("failed", None, "Document archivé pendant l'indexation")
    assert fragments(conn, guide) == []
    assert version(conn, guide) == 0


def test_archiving_cancels_the_pending_synchronisation(conn, config, guide) -> None:
    session = session_factory(conn)()
    document = session.get(Document, guide)
    staff = Principal(user_id=document.uploaded_by, role="admin", institution_id=None)
    archive_document(session, staff, document)

    assert run(conn, config)["succeeded"] == 0
    assert syncs(conn, guide)[0][1:4] == ("failed", None, "Document archivé")


def test_a_synchronisation_left_running_is_recovered(conn, config, guide) -> None:
    conn.execute(
        text(
            "UPDATE document_syncs SET status = 'running', started_at = now() - interval '2 hours'"
            " WHERE document_id = :d"
        ),
        {"d": guide},
    )

    outcomes = run(conn, config)

    assert (outcomes["recovered"], outcomes["succeeded"]) == (1, 1)


def test_a_recent_running_synchronisation_is_left_alone(conn, config, guide) -> None:
    conn.execute(
        text(
            "UPDATE document_syncs SET status = 'running', started_at = now()"
            " WHERE document_id = :d"
        ),
        {"d": guide},
    )

    assert run(conn, config)["succeeded"] == 0


def test_retry_failed_requeues_only_the_failures(conn, config, guide, catalog, uploader) -> None:
    broken = queued_document(conn, config.documents_dir, catalog["isb"], uploader, make_pdf([[""]]))
    run(conn, config)
    session = session_factory(conn)()

    assert queue_reindex(session, "bge-m3", "failed") == 1

    assert syncs(conn, broken)[-1][:2] == (2, "pending")
    assert len(syncs(conn, guide)) == 1


def test_the_fragments_copy_the_program_of_the_document(conn, config, catalog, uploader) -> None:
    document = queued_document(
        conn, config.documents_dir, catalog["iit"], uploader, GUIDE, program=catalog["info"]
    )
    run(conn, config)

    programs = conn.execute(
        text(
            "SELECT DISTINCT program_id, institution_id FROM document_fragments"
            " WHERE document_id = :d"
        ),
        {"d": document},
    ).all()
    assert programs == [(catalog["info"], catalog["iit"])]


def test_the_database_refuses_duplicate_positions_and_invalid_pages(conn, config, guide) -> None:
    run(conn, config)
    row = (
        "INSERT INTO document_fragments (document_id, institution_id, document_version, position,"
        " page_number, content, embedding) SELECT document_id, institution_id, document_version,"
        " {position}, {page}, content, embedding FROM document_fragments"
        " WHERE document_id = :d AND position = 0"
    )
    with pytest.raises(IntegrityError, match="uq_document_fragments"), conn.begin_nested():
        conn.execute(text(row.format(position=0, page=1)), {"d": guide})
    with (
        pytest.raises(IntegrityError, match="ck_document_fragments_page_number"),
        conn.begin_nested(),
    ):
        conn.execute(text(row.format(position=9, page=0)), {"d": guide})


def test_one_synchronisation_at_a_time_per_document(conn, guide) -> None:
    with pytest.raises(IntegrityError, match="one_in_progress"), conn.begin_nested():
        queue(conn, guide, 2)


def test_claimed_work_is_invisible_to_a_second_worker(conn, config, guide) -> None:
    from app.services.indexing import claim_next

    first = session_factory(conn)()
    assert claim_next(first) is not None
    second = Session(bind=conn, join_transaction_mode="create_savepoint")
    assert claim_next(second) is None  # already running


def test_upload_then_new_version_through_the_api_end_to_end(
    api, conn, catalog, uploader, config, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.api.security import Principal, get_principal
    from app.core.config import get_settings
    from app.main import app
    from app.services.retrieval import search
    from tests.indexing_support import fake_vector

    monkeypatch.setattr(get_settings(), "documents_dir", config.documents_dir)
    principal = Principal(user_id=uploader, role="academic_manager", institution_id=catalog["iit"])
    app.dependency_overrides[get_principal] = lambda: principal
    try:
        created = api.post(
            "/api/v1/documents",
            files={"file": ("guide.pdf", GUIDE, "application/pdf")},
            data={"title": "Guide d'admission"},
        )
        assert created.status_code == 201
        document = uuid.UUID(created.json()["id"])
        run(conn, config)
        assert api.get(f"/api/v1/documents/{document}").json()["version"] == 1

        replaced = api.post(
            f"/api/v1/documents/{document}/versions",
            files={"file": ("guide.pdf", GUIDE_V2, "application/pdf")},
        )
        assert replaced.status_code == 201
        run(conn, config)
        # Indexed is not published: a new file is reviewed before students can find it.
        assert replaced.json()["review_state"] == "pending"
        review = f"/api/v1/documents/{document}/review"
        assert api.post(review, json={"action": "publish"}).status_code == 409
        assert api.post(review, json={"action": "approve"}).json()["review_state"] == "approved"
        assert api.post(review, json={"action": "publish"}).json()["review_state"] == "published"
    finally:
        app.dependency_overrides.pop(get_principal, None)

    query = "frais payables en deux tranches"
    with session_factory(conn)() as session:
        [best, *_] = search(session, query, fake_vector(query), institution_id=catalog["iit"])
    assert (best.document_id, best.document_version, best.page_number) == (document, 2, 2)
    assert best.document_title == "Guide d'admission"


# SA-48 — detection of what the queue missed
def test_an_active_document_never_queued_is_indexed_by_the_next_pass(
    conn, config, catalog, uploader
) -> None:
    source_uri, digest = store(config.documents_dir, catalog["iit"], GUIDE)
    document = insert(
        conn,
        "documents",
        institution_id=catalog["iit"],
        title="Importé sans synchronisation",
        source_type="pdf",
        source_uri=source_uri,
        content_hash=digest,
        uploaded_by=uploader,
    )

    outcomes = run(conn, config)

    assert (outcomes["queued"], outcomes["succeeded"]) == (1, 1)
    assert syncs(conn, document)[0][:2] == (1, "succeeded")
    assert len(fragments(conn, document)) == 2


def test_a_new_embedding_model_reindexes_automatically_once(conn, config, guide) -> None:
    run(conn, config)
    upgraded = FakeEmbedder()
    upgraded.model = "bge-m3-v2"

    first = run(conn, config, upgraded)
    second = run(conn, config, upgraded)

    assert (first["queued"], first["succeeded"]) == (1, 1)
    assert (second["queued"], second["succeeded"]) == (0, 0)
    assert syncs(conn, guide)[-1] == (2, "succeeded", 2, None, "bge-m3-v2")
    assert [row[0] for row in fragments(conn, guide)] == [2, 2]


def test_a_failure_with_the_current_model_is_not_retried_forever(
    conn, config, catalog, uploader
) -> None:
    scanned = queued_document(
        conn, config.documents_dir, catalog["iit"], uploader, make_pdf([[""]])
    )
    run(conn, config)

    assert run(conn, config)["queued"] == 0
    assert len(syncs(conn, scanned)) == 1


def test_an_archived_document_is_never_requeued(conn, config, guide) -> None:
    run(conn, config)
    session = session_factory(conn)()
    document = session.get(Document, guide)
    staff = Principal(user_id=document.uploaded_by, role="admin", institution_id=None)
    archive_document(session, staff, document)
    upgraded = FakeEmbedder()
    upgraded.model = "bge-m3-v2"

    assert run(conn, config, upgraded)["queued"] == 0
    assert fragments(conn, guide) == []


# SA-50 — safe concurrency and consistency
def reclaim(conn: Connection, document: uuid.UUID) -> None:
    """What a second worker does after declaring the first one's run stale."""
    conn.execute(
        text(
            "UPDATE document_syncs SET started_at = now() + interval '1 second'"
            " WHERE document_id = :d AND status = 'running'"
        ),
        {"d": document},
    )


def test_a_run_claimed_again_by_another_worker_publishes_nothing(conn, config, guide) -> None:
    outcomes = run(conn, config, FakeEmbedder(before=lambda: reclaim(conn, guide)))

    assert outcomes["superseded"] == 1
    assert fragments(conn, guide) == []
    assert version(conn, guide) == 0
    assert syncs(conn, guide)[0][1] == "running"  # left to the worker that owns it now


def test_a_failure_after_being_claimed_again_does_not_overwrite_the_owner(
    conn, config, guide
) -> None:
    def broken(texts):
        reclaim(conn, guide)
        raise EmbeddingError("Réponse du service d'embeddings invalide")

    broken.model = "bge-m3"
    run(conn, config, broken)

    assert syncs(conn, guide)[0][1:4] == ("running", None, None)


def test_stale_current_fragments_are_taken_out_of_the_search(conn, config, guide) -> None:
    run(conn, config)
    # Rows an older code version could have left: an old version still current.
    conn.execute(
        text(
            "UPDATE document_fragments SET document_version = 0 WHERE document_id = :d"
            " AND position = 1"
        ),
        {"d": guide},
    )

    assert run(conn, config)["repaired"] == 1
    assert [row[1] for row in fragments(conn, guide)] == [0]


def test_two_current_fragments_at_one_position_are_refused(conn, config, guide) -> None:
    run(conn, config)
    duplicate = (
        "INSERT INTO document_fragments (document_id, institution_id, document_version, position,"
        " content, embedding, is_current) SELECT document_id, institution_id, 99, position,"
        " content, embedding, true FROM document_fragments WHERE document_id = :d AND position = 0"
    )
    unique = "uq_document_fragments_current_position"
    with pytest.raises(IntegrityError, match=unique), conn.begin_nested():
        conn.execute(text(duplicate), {"d": guide})


def test_a_version_racing_a_worker_claim_is_refused_without_side_effects(
    api, conn, catalog, uploader, config, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.api.security import Principal, get_principal
    from app.core.config import get_settings
    from app.main import app
    from app.services import documents as service

    monkeypatch.setattr(get_settings(), "documents_dir", config.documents_dir)
    principal = Principal(user_id=uploader, role="academic_manager", institution_id=catalog["iit"])
    app.dependency_overrides[get_principal] = lambda: principal
    try:
        created = api.post(
            "/api/v1/documents",
            files={"file": ("guide.pdf", GUIDE, "application/pdf")},
            data={"title": "Guide"},
        )
        document = created.json()["id"]
        files_before = sorted(config.documents_dir.rglob("*.pdf"))
        refuse = service._refuse_duplicate

        def worker_claims_meanwhile(session, *args) -> None:
            refuse(session, *args)
            session.execute(
                text("UPDATE document_syncs SET status = 'running' WHERE document_id = :d"),
                {"d": document},
            )

        monkeypatch.setattr(service, "_refuse_duplicate", worker_claims_meanwhile)
        response = api.post(
            f"/api/v1/documents/{document}/versions",
            files={"file": ("guide.pdf", GUIDE_V2, "application/pdf")},
        )
    finally:
        app.dependency_overrides.pop(get_principal, None)

    assert response.status_code == 409
    assert sorted(config.documents_dir.rglob("*.pdf")) == files_before  # new file removed
    assert syncs(conn, uuid.UUID(document))[0][:2] == (1, "pending")
