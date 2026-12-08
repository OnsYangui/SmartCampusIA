"""Grounding of claims, fee records, record sources, masters and linguistic content."""

import json
import re
import uuid
from datetime import date

import pytest
from sqlalchemy import Connection
from sqlalchemy.orm import Session

from app.services import answering, knowledge, replies, retrieval
from app.services.guards import unsupported_claims
from app.services.intent import GLOSSARY, subject_of
from app.services.retrieval import Passage
from tests.factories import insert, new_program


def test_dense_retrieval_is_the_active_configuration() -> None:
    assert retrieval.KEYWORD_WEIGHT == 0.0


def passage(content: str) -> Passage:
    key = uuid.uuid4()
    return Passage(key, key, "Page", 1, 1, None, content, 0.9, 0.9, "https://iit.tn/x/")


@pytest.mark.parametrize(
    ("answer", "source"),
    [
        ("Il existe sept types de bourses [1].", "Excellence, Performance, Aide sociale."),
        ("تمنح IIT سبعة أنواع من المنح [1].", "Excellence, Performance."),
        ("La formation dure 4 ans [1].", "Durée : 3 années. Option 4 disponible."),
        ("Le stage dure deux mois [1].", "Un stage d'un mois."),
        ("The course lasts five semesters [1].", "Six semestres."),
        ("Une réduction de 20 % est accordée [1].", "Réduction de 10 %. Salle 20."),
        ("L'inscription ferme en septembre [1].", "Inscriptions ouvertes en juillet."),
        ("L'inscription est gratuite [1].", "Inscription en ligne."),
        ("Le diplôme est accrédité EUR-ACE [1].", "Diplôme d'ingénieur."),
    ],
)
def test_a_claim_the_sources_do_not_state_is_found(answer: str, source: str) -> None:
    assert unsupported_claims(answer, "?", [passage(source)])


@pytest.mark.parametrize(
    ("answer", "source"),
    [
        ("La formation dure 2 ans [1].", "Un cycle de deux (02) années."),
        ("تدوم الدراسة سنتين [1].", "Le cycle dure 2 ans."),
        ("The degree takes three years [1].", "Licence en 3 ans."),
        ("L'inscription ferme en septembre [1].", "Jusqu'au 15 septembre."),
        ("En 1ère année, vous suivez le module [1].", "Première année."),
        ("You may apply online [1].", "Candidature en ligne."),
        ("مع مراعاة الجوانب الاقتصادية [1].", "Aspects économiques."),
    ],
)
def test_a_stated_claim_is_not_flagged(answer: str, source: str) -> None:
    assert unsupported_claims(answer, "?", [passage(source)]) == []


def test_an_amount_without_currency_is_an_amount() -> None:
    assert answering.amounts("La scolarité coûte 5 800 par an.")
    assert answering.amounts("Frais : 5800.")
    assert not answering.amounts("Les frais ont changé en 2026.")
    assert not answering.amounts("La salle 1204 est au premier étage.")


def test_an_unsupported_count_is_refused() -> None:
    raw = json.dumps({"answer": "Sept types de bourses [1].", "citations": [1], "grounded": True})

    result = answering.parse_answer(raw, [passage("Excellence, Performance.")], "Bourses ?")

    assert (result.status, result.guard) == ("no_evidence", "unsupported_claim")


def fee(conn: Connection, program: uuid.UUID, amount: int, **extra) -> None:
    values = {
        "program_id": program,
        "academic_year": "2026-2027",
        "label": "Scolarité",
        "amount": amount,
        "status": "published",
        "source_url": "https://isb.example/tarifs/",
        "verified_on": date(2026, 9, 1),
        "valid_from": date(2026, 1, 1),
    } | extra
    insert(conn, "program_fees", **values)


def test_only_published_current_real_fees_are_quoted(conn: Connection, catalog: dict) -> None:
    program = catalog["gestion"]
    fee(conn, program, 4000, academic_year="2025-2026", valid_until=date(2026, 8, 31))
    fee(conn, program, 4500)
    fee(conn, program, 7777, label="Dossier", status="draft", is_demo=True)
    fee(conn, program, 8888, label="Autre", status="draft")
    fee(conn, program, 9999, label="Ancien", status="archived")

    with Session(bind=conn) as session:
        message, sources = knowledge.fees(session, "gestion", "licence", [], "fr")

    assert "4500 TND" in message and "2026-2027" in message and "Licence en gestion" in message
    assert not re.search("4000|7777|8888|9999", message)
    assert [s.source_url for s in sources] == ["https://isb.example/tarifs/"]
    assert sources[0].fragment_id is None


def test_without_a_publishable_fee_there_is_no_record_answer(
    conn: Connection, catalog: dict
) -> None:
    fee(conn, catalog["gestion"], 7777, status="draft", is_demo=True)

    with Session(bind=conn) as session:
        assert knowledge.fees(session, "gestion", "licence", [], "fr") is None


@pytest.mark.parametrize(
    ("url", "shown"),
    [
        ("https://isb.example/criteres.pdf", "https://isb.example/criteres.pdf"),
        ("https://drive.example.com/private", None),
        ("file:///C:/internal/criteres.pdf", None),
    ],
)
def test_only_the_institution_s_own_public_address_is_linked(
    conn: Connection, catalog: dict, url: str, shown: str | None
) -> None:
    fee(conn, catalog["gestion"], 4500, source_url=url)

    with Session(bind=conn) as session:
        message, sources = knowledge.fees(session, "gestion", "licence", [], "fr")

    assert len(sources) == 1 and sources[0].source_url == shown
    assert "[1]" in message and url not in message


def test_a_master_can_be_recorded_and_its_conditions_answered(
    conn: Connection, catalog: dict
) -> None:
    new_program(
        conn,
        catalog["isb"],
        "ISB-M-MKT",
        name="Mastère en marketing digital",
        type="mastere",
        prerequisites="Licence exigée",
        admission_status="published",
        admission_source_url="https://isb.example/mmd/",
        admission_verified_on=date(2026, 9, 1),
        admission_valid_from=date(2026, 1, 1),
    )

    with Session(bind=conn) as session:
        message, _ = knowledge.admission(session, "marketing", "mastere", [], "fr")

    assert "Licence exigée" in message


def test_every_template_has_five_languages_and_a_review_state() -> None:
    for name, entry in replies.CONTENT.items():
        texts = entry["texts"]
        if len(texts) > 1:
            assert set(texts) == set(replies.LANGUAGES), name
            fields = {frozenset(re.findall(r"\{\w*\}", t)) for t in texts.values()}
            assert len(fields) == 1, name
        assert set(entry["validated"]) <= set(texts), name


def test_a_glossary_spelling_is_recognised_without_code(monkeypatch) -> None:
    assert all(entry["validated"] == [] for entry in GLOSSARY)
    assert subject_of("nheb zorgologie") is None

    monkeypatch.setitem(GLOSSARY[0], "subject", "zorgologie")
    monkeypatch.setitem(GLOSSARY[0], "forms", {"arabizi": "zorgologie"})

    assert subject_of("nheb zorgologie") == "zorgologie"


@pytest.mark.parametrize(
    ("question", "field"),
    [
        ("Le mastère en audit interne ?", "audit"),
        ("Is there an Industry 4.0 master?", "industrie 4.0"),
    ],
)
def test_the_field_of_a_published_master_is_recognised(question: str, field: str) -> None:
    assert subject_of(question) == field
    assert knowledge.level_in(question) == "mastere"
