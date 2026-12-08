"""SA-49 — Automatic processing: background scheduler, woken by uploads, never inside a request."""

import threading
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection

from app import indexing_worker
from app.api.security import Principal, get_principal
from app.core.config import get_settings
from app.main import app
from tests.factories import insert
from tests.indexing_support import make_pdf


@pytest.fixture
def no_scheduler(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(indexing_worker, "_scheduler", None)


def test_wake_brings_the_next_pass_forward(monkeypatch: pytest.MonkeyPatch, no_scheduler) -> None:
    ran = threading.Event()
    monkeypatch.setattr(indexing_worker, "run_once", lambda settings, embed: ran.set())
    settings = get_settings().model_copy(update={"indexing_interval_seconds": 3600})
    scheduler = indexing_worker.start_scheduler(settings)
    assert scheduler is not None
    try:
        assert not ran.wait(0.5)  # an hour until the next tick
        indexing_worker.wake()
        assert ran.wait(5)
    finally:
        scheduler.shutdown(wait=False)


def test_no_scheduler_when_disabled_and_wake_is_harmless(no_scheduler) -> None:
    assert indexing_worker.start_scheduler(get_settings()) is None  # 0 in the tests
    indexing_worker.wake()


def test_uploads_wake_the_worker_and_return_before_any_indexing(
    api: TestClient, conn: Connection, catalog, tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    woken: list[int] = []
    monkeypatch.setattr(indexing_worker, "wake", lambda: woken.append(1))
    monkeypatch.setattr(get_settings(), "documents_dir", tmp_path)
    user = insert(conn, "users", email="reveil@test.tn", password_hash="x", role="admin")
    principal = Principal(user_id=user, role="academic_manager", institution_id=catalog["iit"])
    app.dependency_overrides[get_principal] = lambda: principal
    try:
        created = api.post(
            "/api/v1/documents",
            files={"file": ("a.pdf", make_pdf([["Version 1"]]), "application/pdf")},
            data={"title": "Guide"},
        )
        document = uuid.UUID(created.json()["id"])
        replaced = api.post(
            f"/api/v1/documents/{document}/versions",
            files={"file": ("a.pdf", make_pdf([["Version 2"]]), "application/pdf")},
        )
        refused = api.post(
            "/api/v1/documents",
            files={"file": ("a.pdf", b"not a pdf", "application/pdf")},
            data={"title": "Refusé"},
        )
    finally:
        app.dependency_overrides.pop(get_principal, None)

    assert (created.status_code, replaced.status_code, refused.status_code) == (201, 201, 422)
    assert replaced.json()["version"] == 0  # queued, not indexed inside the request
    assert len(woken) == 2  # a refused upload wakes nothing
