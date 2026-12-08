"""SA-45 / SA-49 — Checks against the real bge-m3 served by Ollama; skipped when it is not there.

ollama pull bge-m3   # then these tests run with the rest of the suite
"""

import math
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
from app.services.indexing import run_pending
from app.services.retrieval import search
from tests.factories import insert
from tests.indexing_support import queue

FIXTURE = Path(__file__).resolve().parents[1] / "scripts" / "rag_eval" / "conditions.pdf"


def _bge_m3_available() -> bool:
    settings = get_settings()
    try:
        tags = httpx.get(f"{settings.ollama_base_url}/api/tags", timeout=2).json()
    except (httpx.HTTPError, ValueError):
        return False
    names = {model.get("name", "").split(":")[0] for model in tags.get("models", [])}
    return settings.embedding_model.split(":")[0] in names


pytestmark = pytest.mark.skipif(not _bge_m3_available(), reason="bge-m3 absent d'Ollama")


@pytest.fixture(scope="module")
def model():
    real = embedder(get_settings())
    yield real
    real.close()


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def test_vectors_have_the_column_dimension_and_unit_length(model) -> None:
    [vector] = model(["Conditions d'admission au cycle ingénieur"])

    assert len(vector) == 1024
    assert math.isclose(math.sqrt(sum(x * x for x in vector)), 1.0, abs_tol=1e-3)


def test_the_same_question_is_closer_across_languages_than_another_topic(model) -> None:
    french, arabic, english, other = model(
        [
            "Quels sont les frais d'inscription ?",
            "ما هي معاليم التسجيل؟",
            "What are the registration fees?",
            "Où se trouve la bibliothèque du campus ?",
        ]
    )

    assert cosine(french, arabic) > cosine(french, other)
    assert cosine(french, english) > cosine(french, other)


def test_a_real_pdf_is_indexed_and_found_in_every_language(
    conn: Connection, model, tmp_path: Path
) -> None:
    institution = insert(conn, "institutions", code="LIVE", name="Live")
    user = insert(conn, "users", email="live@test.tn", password_hash="x", role="admin")
    source_uri = f"{institution}/{uuid.uuid4()}.pdf"
    (tmp_path / str(institution)).mkdir()
    shutil.copy(FIXTURE, tmp_path / source_uri)
    document = insert(
        conn,
        "documents",
        institution_id=institution,
        title="Conditions",
        source_type="pdf",
        source_uri=source_uri,
        content_hash="0" * 64,
        uploaded_by=user,
    )
    queue(conn, document, 1)
    config = replace(indexing_config(get_settings()), documents_dir=tmp_path)

    def session() -> Session:
        return Session(bind=conn, join_transaction_mode="create_savepoint")

    assert run_pending(session, config, model)["succeeded"] == 1
    assert (
        conn.execute(
            text("SELECT count(*) FROM document_fragments WHERE document_id = :d AND is_current"),
            {"d": document},
        ).scalar_one()
        > 10
    )

    # The ISB management bachelor (section 4) asked in four languages.
    with session() as db:
        for question in (
            "Qui peut s'inscrire en licence de gestion à l'ISB ?",
            "Who can enroll in the ISB management bachelor?",
            "من يمكنه التسجيل في الإجازة في التصرف؟",
            "chkoun ynajem ysajel fi licence gestion fi ISB ?",
        ):
            passages = search(db, question, model([question])[0], institution_id=institution)
            assert any((p.section_title or "").startswith("4.") for p in passages[:3]), question
