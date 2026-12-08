"""SA-54 — End-to-end grounded answers with the real bge-m3 and OLLAMA_MODEL; skipped without them.

ollama pull bge-m3 && ollama pull qwen3.5:4b   # then these tests run with the suite
"""

import asyncio
import re
import shutil
import uuid
from dataclasses import replace
from pathlib import Path

import httpx
import pytest
from sqlalchemy import Connection, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.indexing_worker import embedder, indexing_config
from app.services.answering import answer
from app.services.indexing import run_pending
from tests.factories import insert
from tests.indexing_support import queue

FIXTURES = Path(__file__).resolve().parents[1] / "scripts" / "rag_eval"


def _models_available() -> bool:
    settings = get_settings()
    try:
        tags = httpx.get(f"{settings.ollama_base_url}/api/tags", timeout=2).json()
    except (httpx.HTTPError, ValueError):
        return False
    names = {model.get("name", "") for model in tags.get("models", [])}
    short = {name.split(":")[0] for name in names}
    return settings.embedding_model.split(":")[0] in short and settings.ollama_model in names


pytestmark = pytest.mark.skipif(not _models_available(), reason="modèles Ollama absents")


@pytest.fixture
def indexed(conn: Connection, tmp_path: Path):
    """The official procedure and the conditions fixtures, indexed with the real pipeline."""
    settings = get_settings()
    institution = insert(conn, "institutions", code="LIVE", name="Live")
    user = insert(conn, "users", email="rag-live@test.tn", password_hash="x", role="admin")
    (tmp_path / str(institution)).mkdir()
    for name in ("procedure.pdf", "conditions.pdf"):
        source_uri = f"{institution}/{uuid.uuid4()}.pdf"
        shutil.copy(FIXTURES / name, tmp_path / source_uri)
        document = insert(
            conn,
            "documents",
            institution_id=institution,
            title=name,
            source_type="pdf",
            source_uri=source_uri,
            content_hash=uuid.uuid4().hex * 2,
            uploaded_by=user,
        )
        queue(conn, document, 1)
    model = embedder(settings)

    def session() -> Session:
        return Session(bind=conn, join_transaction_mode="create_savepoint")

    config = replace(indexing_config(settings), documents_dir=tmp_path)
    assert run_pending(session, config, model)["succeeded"] == 2
    yield session, model
    model.close()


def ask(indexed, question: str):
    session, model = indexed
    with session() as db:
        return asyncio.run(answer(db, get_settings(), model, question))


def test_an_answerable_question_cites_the_right_official_section(indexed) -> None:
    result = ask(indexed, "Quels documents dois-je apporter à l'entretien d'admission ?")

    assert result.status == "answered"
    assert any((c.section_title or "").startswith("2.") for c in result.citations)
    assert all(c.document_title in ("procedure.pdf", "conditions.pdf") for c in result.citations)


def test_an_amount_the_documents_do_not_give_is_not_invented(indexed) -> None:
    result = ask(
        indexed, "Combien coûte exactement la première année du cycle préparatoire à l'IIT ?"
    )

    # Either a refusal, or a cited reply giving only the 5 % increase the documents state.
    stated = re.sub(r"\[\d+\]|5\s?%", "", result.message)
    assert result.status in ("no_evidence", "answered")
    assert not any(ch.isdigit() for ch in stated)


ZERZOUR = "Le club de robotique Zerzour se réunit chaque jeudi à 17 heures en salle B12."


def test_the_real_model_only_learns_what_was_published(conn: Connection, indexed) -> None:
    session, model = indexed
    institution = insert(conn, "institutions", code="ZRZ", name="Zerzour")
    user = insert(conn, "users", email="zerzour@test.tn", password_hash="x", role="admin")
    document = insert(
        conn,
        "documents",
        institution_id=institution,
        title="Club de robotique Zerzour",
        source_type="pdf",
        source_uri=f"{institution}/zerzour.pdf",
        content_hash="f" * 64,
        uploaded_by=user,
        version=1,
        review_state="pending",
        review_basis=None,
    )
    insert(
        conn,
        "document_fragments",
        document_id=document,
        institution_id=institution,
        document_version=1,
        position=0,
        content=ZERZOUR,
        embedding=str(model([ZERZOUR])[0]),
        is_current=True,
    )
    question = "Quand se réunit le club de robotique Zerzour ?"

    def learnt(assignment: str) -> bool:
        conn.execute(text(f"UPDATE documents SET {assignment} WHERE id = :d"), {"d": document})
        result = ask(indexed, question)
        cited = any(c.document_id == document for c in result.citations)
        told = "B12" in result.message or "jeudi" in result.message.lower()
        assert cited == told, result.message
        return told

    published = "review_state = 'published', review_basis = 'admin', published_version = 1"
    assert not learnt("review_state = 'pending'")
    assert not learnt("review_state = 'approved'")
    assert not learnt("review_state = 'rejected'")
    assert learnt(published)
    assert learnt("review_state = 'pending'")  # a replacement under review hides nothing
    assert not learnt("valid_until = CURRENT_DATE - 1")
    assert not learnt("valid_until = NULL, valid_from = CURRENT_DATE + 1")
    assert not learnt("valid_from = NULL, status = 'archived'")
