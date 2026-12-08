"""Batch 4 — document validity (T22) and analytics seen by one institution only (T23)."""

import uuid
from collections.abc import Callable, Iterator
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text
from sqlalchemy.orm import Session

from app.api.security import Principal, get_principal
from app.main import app
from app.services import answering
from app.services.retrieval import search
from tests.factories import insert
from tests.indexing_support import fake_vector

TODAY = date.today()
CONTENT = "La licence en informatique dure trois ans."


@pytest.fixture
def login() -> Iterator[Callable[..., None]]:
    def as_user(role: str, institution: uuid.UUID | None = None) -> None:
        principal = Principal(user_id=uuid.uuid4(), role=role, institution_id=institution)
        app.dependency_overrides[get_principal] = lambda: principal

    yield as_user
    app.dependency_overrides.pop(get_principal, None)


def document(conn: Connection, institution: uuid.UUID, **values) -> uuid.UUID:
    user = insert(
        conn, "users", email=f"{uuid.uuid4().hex}@test.tn", password_hash="x", role="admin"
    )
    key = insert(
        conn,
        "documents",
        institution_id=institution,
        title="Licence en informatique",
        source_type="web_page",
        source_uri=f"https://iit.tn/{uuid.uuid4().hex}/",
        content_hash="a" * 64,
        uploaded_by=user,
        version=1,
        **values,
    )
    insert(
        conn,
        "document_fragments",
        document_id=key,
        institution_id=institution,
        document_version=1,
        position=0,
        content=CONTENT,
        embedding=str(fake_vector(CONTENT)),
        is_current=True,
    )
    return key


def found(conn: Connection) -> set[uuid.UUID]:
    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
        return {p.document_id for p in search(session, CONTENT, fake_vector(CONTENT), limit=5)}


def test_an_expired_document_is_no_longer_cited(conn: Connection, catalog: dict) -> None:
    current = document(conn, catalog["iit"], valid_until=TODAY)
    document(conn, catalog["iit"], valid_until=TODAY - timedelta(days=1))

    assert found(conn) == {current}


def test_validity_and_owner_are_set_and_not_lost(
    api: TestClient, conn: Connection, catalog: dict, login
) -> None:
    key = document(conn, catalog["iit"])
    login("admin")
    path = f"/api/v1/documents/{key}"

    set_ = api.put(
        path,
        json={"title": "Licence", "valid_until": "2027-09-01", "owner": " Scolarité IIT "},
    )
    renamed = api.put(path, json={"title": "Licence 2"})
    cleared = api.put(path, json={"title": "Licence 2", "valid_until": None})

    assert (set_.json()["valid_until"], set_.json()["owner"]) == ("2027-09-01", "Scolarité IIT")
    assert renamed.json()["valid_until"] == "2027-09-01"
    assert (cleared.json()["valid_until"], cleared.json()["owner"]) == (None, "Scolarité IIT")


def test_staff_are_reminded_of_expired_and_expiring_documents(
    api: TestClient, conn: Connection, catalog: dict, login
) -> None:
    expired = document(conn, catalog["iit"], valid_until=TODAY - timedelta(days=3))
    soon = document(conn, catalog["iit"], valid_until=TODAY + timedelta(days=10))
    document(conn, catalog["iit"], valid_until=TODAY + timedelta(days=90))
    login("admin")

    body = api.get("/api/v1/stats/documents").json()

    kinds = {d["id"]: {i["kind"] for i in d["issues"]} & {"expired", "expiring"} for d in body}
    assert {k for k, v in kinds.items() if v} == {str(expired), str(soon)}
    assert kinds[str(expired)] == {"expired"} and kinds[str(soon)] == {"expiring"}


def refuse(monkeypatch) -> None:
    async def reply(*_args, **_kwargs) -> str:
        return '{"answer": "", "citations": [], "grounded": false}'

    monkeypatch.setattr(answering, "reply", reply)
    monkeypatch.setattr(answering, "_retrieve", lambda *_: [])


def test_a_manager_counts_only_questions_about_their_institution(
    api: TestClient, conn: Connection, catalog: dict, login, monkeypatch
) -> None:
    refuse(monkeypatch)
    codes = dict(conn.execute(text("SELECT id, code FROM institutions")).all())
    conversation = api.post("/api/v1/sessions").json()["id"]
    for message in (
        f"Date limite à l'{codes[catalog['iit']]} ?",
        f"Frais à l'{codes[catalog['isb']]} ?",
        "Quelle est la date limite ?",
    ):
        api.post("/api/v1/chat", json={"conversation_id": conversation, "message": message})

    def questions() -> int:
        return api.get("/api/v1/stats/assistant").json()["questions"]

    login("academic_manager", catalog["iit"])
    assert questions() == 1
    login("academic_manager", catalog["isb"])
    assert questions() == 1
    login("admin")
    assert questions() == 3
