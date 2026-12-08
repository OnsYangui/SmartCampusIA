"""Only reviewed, published and currently valid knowledge reaches a student."""

import uuid
from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlalchemy import Connection, text
from sqlalchemy.orm import Session

from app.core.security import Principal
from app.models import AuditLog, Document
from app.services import answering, knowledge
from app.services import documents as service
from app.services.retrieval import search
from tests.factories import insert, new_program

TODAY = date.today()
SECRET = "Le club Zerzour de la formation fictive coûte 999 DT. Contact (+216) 11 222 333."
VECTOR = [1.0] + [0.0] * 1023
HIDDEN = {
    "pending": {"review_state": "pending", "review_basis": None},
    "approved_not_published": {"review_state": "approved"},
    "rejected": {"review_state": "rejected", "review_basis": None},
    "archived": {"status": "archived"},
    "expired": {"valid_until": TODAY - timedelta(days=1)},
    "not_yet_valid": {"valid_from": TODAY + timedelta(days=1)},
}


def page(conn: Connection, institution: uuid.UUID, **values) -> uuid.UUID:
    user = insert(conn, "users", email=f"{uuid.uuid4()}@t.tn", password_hash="x", role="admin")
    document = insert(
        conn,
        "documents",
        institution_id=institution,
        title="Contact fictif",
        source_type="web_page",
        source_uri=f"https://iit.tn/contact-{uuid.uuid4()}/",
        content_hash="e" * 64,
        uploaded_by=user,
        version=1,
        **values,
    )
    insert(
        conn,
        "document_fragments",
        document_id=document,
        institution_id=institution,
        document_version=1,
        position=0,
        content=SECRET,
        embedding=str(VECTOR),
        is_current=True,
    )
    return document


@pytest.mark.parametrize("state", HIDDEN)
def test_a_hidden_document_reaches_no_student_path(conn: Connection, catalog, state: str) -> None:
    document = page(conn, catalog["iit"], **HIDDEN[state])
    with Session(conn, join_transaction_mode="create_savepoint") as session:
        assert search(session, "club Zerzour", VECTOR) == []
        assert knowledge.contacts(session, None, [], "fr") is None
        assert not any("iit.tn" in s for s in answering.official_sites(session, "IIT"))
        assert service.indexed_file(session, Path("."), document, 1) is None


def test_a_published_document_is_found(conn: Connection, catalog) -> None:
    page(conn, catalog["iit"])
    with Session(conn, join_transaction_mode="create_savepoint") as session:
        assert [p.content for p in search(session, "club", VECTOR)] == [SECRET]
        assert knowledge.contacts(session, None, [], "fr") is not None


def test_review_is_explicit_scoped_and_recorded(conn: Connection, catalog) -> None:
    document = page(conn, catalog["iit"], review_state="pending", review_basis=None)
    with Session(conn, join_transaction_mode="create_savepoint") as session:
        found = session.get(Document, document)
        other = Principal(
            user_id=found.uploaded_by, role="academic_manager", institution_id=catalog["isb"]
        )
        assert service.get_document(session, other, document) is None  # another institution
        staff = Principal(user_id=found.uploaded_by, role="admin", institution_id=None)
        service.review_document(session, staff, found, "approve")
        assert search(session, "club", VECTOR) == []  # approved is not yet published
        service.review_document(session, staff, found, "publish")
        assert search(session, "club", VECTOR)
        assert found.institution_confirmed_on is None  # approval is not a confirmation
        service.review_document(session, staff, found, "reject", reason="fictif")
        assert search(session, "club", VECTOR) == []
        actions = [a.action for a in session.query(AuditLog).filter_by(entity_id=document)]
        assert sorted(actions) == ["approve", "publish", "reject"]


def test_an_admission_record_waits_for_its_effective_date(conn: Connection, catalog) -> None:
    program = new_program(conn, catalog["iit"], "FUTUR", name="Licence en astronomie")
    conn.execute(
        text(
            "UPDATE programs SET prerequisites = 'Bac', admission_source_url = 'https://iit.tn/x', "
            "admission_verified_on = :today, admission_valid_from = :later, "
            "admission_status = 'published' WHERE id = :id"
        ),
        {"today": TODAY, "later": TODAY + timedelta(days=30), "id": program},
    )
    with Session(conn, join_transaction_mode="create_savepoint") as session:
        assert knowledge.admission(session, "astronomie", None, [], "fr") is None


def test_demo_fees_cannot_be_published(conn: Connection, catalog) -> None:
    from sqlalchemy.exc import IntegrityError

    program = new_program(conn, catalog["iit"], "DEMO")
    with pytest.raises(IntegrityError), conn.begin_nested():
        insert(
            conn,
            "program_fees",
            program_id=program,
            label="DÉMO",
            amount=1,
            academic_year="2026-2027",
            is_demo=True,
            status="published",
            valid_from=TODAY,
        )


def replacement(conn: Connection, document: uuid.UUID, institution: uuid.UUID) -> None:
    """Version 2, indexed and waiting for review beside the published version 1."""
    insert(
        conn,
        "document_fragments",
        document_id=document,
        institution_id=institution,
        document_version=2,
        position=0,
        content="Nouveau texte.",
        embedding=str(VECTOR),
        is_current=False,
    )
    conn.execute(
        text("UPDATE documents SET version = 2, review_state = 'pending' WHERE id = :d"),
        {"d": document},
    )


def test_the_published_version_stays_until_the_replacement_is_published(conn, catalog) -> None:
    document = page(conn, catalog["iit"])
    replacement(conn, document, catalog["iit"])

    def served(session: Session) -> list[str]:
        return [p.content for p in search(session, "club", VECTOR)]

    with Session(conn, join_transaction_mode="create_savepoint") as session:
        found = session.get(Document, document)
        staff = Principal(user_id=found.uploaded_by, role="admin", institution_id=None)
        assert served(session) == [SECRET]
        service.review_document(session, staff, found, "approve")
        assert served(session) == [SECRET]  # approved is not yet online
        service.review_document(session, staff, found, "publish")
        assert served(session) == ["Nouveau texte."] and found.published_version == 2


def test_rejecting_a_replacement_keeps_the_published_version(conn, catalog) -> None:
    document = page(conn, catalog["iit"])
    replacement(conn, document, catalog["iit"])
    with Session(conn, join_transaction_mode="create_savepoint") as session:
        found = session.get(Document, document)
        staff = Principal(user_id=found.uploaded_by, role="admin", institution_id=None)
        service.review_document(session, staff, found, "reject")
        assert [p.content for p in search(session, "club", VECTOR)] == [SECRET]
        assert found.published_version == 1 and found.review_basis == "admin"


def test_the_contact_note_says_what_is_recorded(conn, catalog) -> None:
    document = page(conn, catalog["iit"])
    with Session(conn, join_transaction_mode="create_savepoint") as session:
        assert "attente" in knowledge.contacts(session, None, [], "fr")[0]
        found = session.get(Document, document)
        staff = Principal(user_id=found.uploaded_by, role="admin", institution_id=None)
        service.review_document(session, staff, found, "confirm", confirmed_by="Scolarité")
        answer = knowledge.contacts(session, None, [], "fr")[0]
        assert "confirmée par l'établissement" in answer and "attente" not in answer
