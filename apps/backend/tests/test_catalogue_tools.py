"""SA-65 contract tests with controlled records and no migrations."""

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.agents import configuration, registry
from app.agents.routing import catalogue_request
from app.schemas.agent_config import AgentState
from app.schemas.chat import ChatTurn
from app.services import catalog
from app.services.replies import ASK_FEES
from app.services.retrieval import Passage
from tests.test_agent_tools import (
    QUESTION,
    answer,
    client,
    request_both,
    streamed,
    stub_pipeline,
    visitor_actor,
)

PROGRAM = "Informations sur la Licence en informatique ?"
FEES = "Quels sont les frais pour la Licence en informatique en 2026-2027 ?"
DOCUMENTS = "Quels documents pour la Licence en informatique ?"
BUNDLE = (
    "Quelles sont les conditions d’admission et les tarifs pour la Licence en informatique "
    "en 2026-2027 ?"
)


@pytest.fixture(scope="session")
def migrated_database():
    """No database fixture is needed by this module."""


@pytest.fixture
def business(monkeypatch):
    monkeypatch.setattr(configuration, "read_configuration", lambda _: AgentState())
    today = date.today()
    db = Mock()
    school = SimpleNamespace(id=uuid4(), code="IIT", name="Institut International de Technologie")
    program = SimpleNamespace(
        id=uuid4(),
        code="IIT-LIC-INFO",
        name="Licence en informatique",
        field="Informatique",
        type="licence",
        duration_years=3,
        institution=school,
        admission_is_demo=False,
        description="Cycles de programmation et de systèmes.",
        valid_from=today - timedelta(days=10),
        valid_until=today + timedelta(days=10),
    )
    fee = SimpleNamespace(
        program_id=program.id,
        label="Scolarité",
        academic_year="2026-2027",
        amount=Decimal("3100.500"),
        currency="TND",
        payment_terms="par semestre",
        is_demo=False,
        status="published",
        source_url="https://iit.tn/tarifs",
        verified_on=today,
        valid_from=today - timedelta(days=5),
        valid_until=today + timedelta(days=5),
    )
    db.scalars.return_value = [program]
    fee_api = Mock(return_value=[fee])
    admission_api = Mock(
        return_value=catalog.Requirements(
            ["Mathématiques"],
            Decimal("12"),
            "Admission sur dossier",
            "https://iit.tn/admissions",
            today,
            today - timedelta(days=5),
            today + timedelta(days=5),
        )
    )
    audit = Mock()
    monkeypatch.setattr(registry, "ActionLog", audit)
    monkeypatch.setattr(catalog, "list_published_fees", fee_api)
    monkeypatch.setattr(catalog, "published_requirements", admission_api)
    return SimpleNamespace(
        db=db,
        program=program,
        fee=fee,
        fee_api=fee_api,
        admission_api=admission_api,
        audit=audit,
        today=today,
    )


def test_published_program_has_an_institution_duration_and_validity(business):
    result = answer(business.db, PROGRAM)
    assert result.status == "answered"
    assert business.program.institution.name in result.message and "Durée : 3" in result.message
    assert f"{business.program.valid_until:%d/%m/%Y}" in result.message
    assert result.citations[0].source_url is None
    business.audit.return_value.reserve.assert_called_once()
    business.fee_api.assert_not_called()


def test_search_reuses_paginated_catalogue_service(business, monkeypatch):
    listing = Mock(return_value=([business.program], 6))
    monkeypatch.setattr(catalog, "list_programs", listing)
    result = answer(business.db, "Quelles formations en informatique à l’IIT ?")
    arguments = listing.call_args.args[1]
    assert arguments.q == "informatique" and arguments.institution == "IIT"
    assert "Résultats partiels" in result.message


def test_not_found_and_ambiguous_programmes(business):
    assert answer(business.db, "Informations sur IIT-LIC-ABSENT ?").guard == "not_found"
    duplicate = SimpleNamespace(
        **(
            vars(business.program)
            | {"code": "ISB-LIC-INFO", "institution": SimpleNamespace(code="ISB")}
        )
    )
    business.db.scalars.return_value.append(duplicate)
    result = answer(business.db, PROGRAM)
    assert result.status == "clarification"
    assert "IIT-LIC-INFO" in result.message and "ISB-LIC-INFO" in result.message
    business.fee_api.assert_not_called()


def test_published_fee_preserves_decimal_currency_dates_and_source(business):
    result = answer(business.db, FEES)
    assert "3100.500 TND" in result.message and "2026-2027" in result.message
    assert "par semestre" in result.message
    assert f"{business.fee.valid_from:%d/%m/%Y}" in result.message
    assert f"{business.fee.valid_until:%d/%m/%Y}" in result.message
    assert f"{business.fee.verified_on:%d/%m/%Y}" in result.citations[0].document_title
    assert result.citations[0].source_url == business.fee.source_url
    business.fee_api.assert_called_once_with(
        business.db, business.program.id, business.today, "2026-2027"
    )


@pytest.mark.parametrize(
    "override",
    [
        {"status": "draft"},
        {"is_demo": True},
        {"valid_until": date(2000, 1, 1)},
        {"valid_from": date(2100, 1, 1)},
        {"academic_year": "2025-2026"},
        {"program_id": uuid4()},
        None,
    ],
)
def test_unpublished_out_of_scope_and_missing_fees_are_not_presented(business, override):
    business.fee_api.return_value = (
        [SimpleNamespace(**(vars(business.fee) | override))] if override is not None else []
    )
    result = answer(business.db, FEES)
    assert result.guard == "unavailable"
    assert "Aucun tarif publié" in result.message and not result.citations


def test_missing_payment_period_is_never_inferred(business):
    business.fee.payment_terms = None
    result = answer(business.db, FEES)
    assert "Modalités de paiement non précisées." in result.message
    assert "par semestre" not in result.message


def test_bundle_resolves_once_and_returns_both_published_sources(business):
    result = answer(business.db, BUNDLE)
    assert [source.source_url for source in result.citations] == [
        "https://iit.tn/admissions",
        "https://iit.tn/tarifs",
    ]
    assert "12/20" in result.message and "3100.500 TND" in result.message
    business.db.scalars.assert_called_once()
    business.audit.return_value.reserve.assert_called_once()


@pytest.mark.parametrize(
    ("published", "notice"),
    [(False, "ne sont pas publiées"), (True, "aucune information exploitable")],
    ids=["not-published", "published-empty"],
)
def test_bundle_keeps_fee_when_admission_is_missing(business, monkeypatch, published, notice):
    if published:
        business.admission_api.return_value = replace(
            business.admission_api.return_value,
            bac_sections=[],
            min_bac_average=None,
            prerequisites="  ",
        )
    else:
        business.admission_api.return_value = None
    seen, retrieve = stub_pipeline(monkeypatch, "")
    result = answer(business.db, BUNDLE)
    assert result.status == "answered"
    assert notice in result.message
    assert "3100.500 TND" in result.message
    assert [citation.source_url for citation in result.citations] == ["https://iit.tn/tarifs"]
    api = client(monkeypatch, business.db, owner=SimpleNamespace(id=uuid4()))
    response, stream, _ = request_both(api, BUNDLE)
    assert response.status_code == stream.status_code == 200
    payload = response.json()
    assert payload == streamed(stream)["final"]
    assert notice in payload["message"]
    assert len(payload["citations"]) == 1
    assert not seen
    retrieve.assert_not_called()


def test_comparable_published_fees_in_conflict_are_labelled(business):
    business.fee_api.return_value.append(
        SimpleNamespace(
            **(
                vars(business.fee)
                | {"amount": Decimal("3300"), "source_url": "https://iit.tn/info"}
            )
        )
    )
    result = answer(business.db, FEES)
    assert "se contredisent" in result.message
    assert len(result.citations) == 2


@pytest.mark.parametrize(("year", "conflict"), [("2026-2027", True), ("2025-2026", False)])
def test_mixed_question_preserves_sources_and_reports_comparable_conflict(
    business, monkeypatch, year, conflict
):
    excerpt = Passage(
        uuid4(),
        uuid4(),
        "Licence en informatique",
        2,
        1,
        "Inscription",
        f"Copie de la carte d’identité.\nScolarité {year} : 3500 TND par semestre.",
        1,
        0.95,
        "https://iit.tn/guide/",
    )
    _, retrieve = stub_pipeline(
        monkeypatch, "Joignez une copie de la carte d’identité [1].", [excerpt]
    )
    result = answer(business.db, f"{BUNDLE} {DOCUMENTS}")
    assert ("Écart avec les documents" in result.message) is conflict
    assert {item.source_url for item in result.citations} == {
        "https://iit.tn/admissions",
        "https://iit.tn/tarifs",
        "https://iit.tn/guide/",
    }
    assert retrieve.call_args.kwargs["program_id"] == business.program.id
    assert retrieve.call_args.args[-1] == ["IIT"]
    business.audit.return_value.reserve.assert_called_once()


def test_new_tools_use_the_same_permissions_and_argument_validation(business, monkeypatch):
    runner = registry.TurnTools(business.db, visitor_actor())
    with pytest.raises(ValidationError):
        runner.execute(
            registry.FEES_TOOL,
            {"program_query": "Licence en informatique", "academic_year": "2026-2030"},
        )
    monkeypatch.setattr(registry, "ALLOWED_TOOLS", frozenset({registry.ADMISSION_TOOL}))
    with pytest.raises(registry.ToolUnavailable):
        runner.execute(registry.FEES_TOOL, {"program_query": "Licence en informatique"})
    assert answer(business.db, FEES).guard == "tool_unavailable"
    business.db.scalars.assert_not_called()


def test_price_failure_is_503_rather_than_an_absent_price(business, monkeypatch):
    business.fee_api.side_effect = SQLAlchemyError("Catalogue indisponible")
    monkeypatch.setattr("app.api.routes.chat._failed", Mock())
    api = client(monkeypatch, business.db, owner=SimpleNamespace(id=uuid4()))
    conversation = uuid4()
    result = api.post("/chat", json={"conversation_id": str(conversation), "message": FEES})
    stream = api.post(f"/sessions/{conversation}/messages", json={"message": FEES})
    assert result.status_code == streamed(stream)["error"]["status"] == 503


def test_invalid_catalogue_record_is_a_provider_failure(business):
    business.fee.currency = None
    with pytest.raises(registry.ToolExecutionError):
        answer(business.db, FEES)


@pytest.mark.parametrize("question", [PROGRAM, FEES, QUESTION, BUNDLE])
def test_json_and_sse_expose_identical_catalogue_facts(business, monkeypatch, question):
    stub_pipeline(monkeypatch, "La moyenne minimale au bac est de 12/20 [1].")
    api = client(monkeypatch, business.db, owner=SimpleNamespace(id=uuid4()))
    conversation = uuid4()
    result = api.post("/chat", json={"conversation_id": str(conversation), "message": question})
    stream = api.post(f"/sessions/{conversation}/messages", json={"message": question})
    assert result.status_code == 200
    assert result.json() == streamed(stream)["final"]


def test_general_and_documentary_questions_do_not_select_a_catalogue_tool(business):
    assert catalogue_request(DOCUMENTS) is None
    assert answer(business.db, "Bonjour").status == "smalltalk"
    business.audit.assert_not_called()


def test_general_tariff_question_requests_a_programme_without_searching_documents(
    business, monkeypatch
):
    _, retrieve = stub_pipeline(monkeypatch, "")
    result = answer(business.db, "Quels sont les tarifs ?")
    assert result.status == "clarification"
    retrieve.assert_not_called()
    business.fee_api.assert_not_called()


def test_mixed_question_cannot_associate_documents_to_a_different_programme(business, monkeypatch):
    _, retrieve = stub_pipeline(monkeypatch, "")
    result = answer(business.db, f"{FEES} Quels documents pour la Licence en gestion ?")
    assert result.status == "clarification"
    retrieve.assert_not_called()
    business.fee_api.assert_not_called()


def test_tariff_follow_up_inherits_the_year_before_looking_up_the_programme(business):
    history = (
        ChatTurn(role="user", content="Quels sont les tarifs en 2026-2027 ?"),
        ChatTurn(role="assistant", content=ASK_FEES["fr"]),
    )
    result = answer(business.db, "Licence en informatique", history)
    assert result.status == "answered"
    business.fee_api.assert_called_once_with(
        business.db, business.program.id, business.today, "2026-2027"
    )


def test_new_dossier_question_after_tariff_clarification_keeps_conversation_history(
    business, monkeypatch
):
    _, retrieve = stub_pipeline(monkeypatch, "")
    monkeypatch.setattr("app.services.answering.official_sites", lambda *_: [])
    history = (
        ChatTurn(role="user", content="Quelles sont les conditions en licence informatique ?"),
        ChatTurn(role="user", content="Et les frais ?"),
        ChatTurn(role="assistant", content=ASK_FEES["fr"]),
    )
    answer(business.db, "Et le dossier ?", history)
    assert retrieve.called
    business.fee_api.assert_not_called()
