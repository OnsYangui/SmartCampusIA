"""Regression coverage for catalogue authority and a mid-turn RAG switch."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.agents import configuration
from app.api.routes import chat
from app.schemas.agent_config import AgentState
from app.services import answering, catalog, knowledge
from app.services.retrieval import Passage
from tests.test_agent_tools import MIXED, answer, client, streamed, stub_pipeline
from tests.test_catalogue_tools import business as business

LISTING = "Quelles filières en informatique ?"
DOCUMENT = "Quels documents pour la Licence en informatique ?"
AVAILABLE = "Proposez-vous une Licence en informatique ?"
IIT = "Quelles filières en informatique à l’IIT ?"
ISB = "Quelles filières en gestion à l’ISB ?"
ISB_DOCUMENT = "Quels documents pour la Licence en gestion à l’ISB ?"


@pytest.fixture(scope="session")
def migrated_database():
    """Catalogue, document and model doubles need no database migration."""


def brochure():
    return Passage(
        uuid4(),
        uuid4(),
        "Licence en informatique",
        2,
        3,
        "Inscription",
        "Le dossier comprend une copie de la carte d’identité.",
        1,
        0.95,
        "https://iit.tn/guide/",
    )


@pytest.mark.parametrize("document_exists", [True, False])
def test_catalogue_absence_cannot_be_overridden_by_documentary_listing(
    business, monkeypatch, document_exists
):
    listing = Mock(return_value=([], 0))
    legacy_pages = Mock(return_value=[("IIT", brochure())] if document_exists else [])
    monkeypatch.setattr(catalog, "list_programs", listing)
    monkeypatch.setattr(knowledge, "_passages", legacy_pages)
    seen, retrieve = stub_pipeline(monkeypatch, "")

    result = answer(business.db, LISTING)

    assert result.status == "no_evidence" and "catalogue publié" in result.message
    assert not result.citations and not seen
    assert listing.call_args.args[1].q == "informatique"
    business.audit.return_value.reserve.assert_called_once()
    legacy_pages.assert_not_called()
    retrieve.assert_not_called()


def test_catalogue_confirmation_and_documentary_complement_keep_distinct_citations(
    business, monkeypatch
):
    source = brochure()
    listing = Mock(return_value=([business.program], 1))
    monkeypatch.setattr(catalog, "list_programs", listing)
    _, retrieve = stub_pipeline(
        monkeypatch, "Le dossier comprend une copie de la carte d’identité [1].", [source]
    )

    result = answer(business.db, f"{LISTING} {DOCUMENT}")

    assert result.status == "answered"
    assert "Formation publiée" in result.message and business.program.name in result.message
    assert [item.fragment_id for item in result.citations] == [source.fragment_id, None]
    assert result.citations[0].source_url == source.source_url
    assert retrieve.call_args.kwargs["program_id"] == business.program.id
    business.audit.return_value.reserve.assert_called_once()


def test_catalogue_failure_returns_503_and_never_falls_back_to_documents(business, monkeypatch):
    monkeypatch.setattr(catalog, "list_programs", Mock(side_effect=SQLAlchemyError("unavailable")))
    monkeypatch.setattr(chat, "_failed", Mock())
    _, retrieve = stub_pipeline(monkeypatch, "", [brochure()])
    api = client(monkeypatch, business.db, owner=SimpleNamespace(id=uuid4()))
    conversation = uuid4()

    result = api.post("/chat", json={"conversation_id": str(conversation), "message": LISTING})
    stream = api.post(f"/sessions/{conversation}/messages", json={"message": LISTING})

    assert result.status_code == streamed(stream)["error"]["status"] == 503
    retrieve.assert_not_called()


def test_named_availability_uses_catalogue_without_documentary_substitute(business, monkeypatch):
    _, retrieve = stub_pipeline(monkeypatch, "", [brochure()])
    assert answer(business.db, AVAILABLE).status == "answered"
    business.db.scalars.assert_called_once()
    retrieve.assert_not_called()


def test_programme_intent_without_explicit_listing_template_uses_catalogue(business, monkeypatch):
    listing = Mock(return_value=([business.program], 1))
    monkeypatch.setattr(catalog, "list_programs", listing)
    _, retrieve = stub_pipeline(monkeypatch, "")
    result = answer(business.db, "Filières en informatique ?")
    assert result.status == "answered"
    assert listing.call_args.args[1].q == "informatique"
    retrieve.assert_not_called()


def test_explicit_documentary_listing_preserves_citation_without_confirming_availability(
    business, monkeypatch
):
    source = brochure()
    _, retrieve = stub_pipeline(monkeypatch, "Licence en informatique [1].", [source])
    result = answer(business.db, "Quelles filières en informatique figurent dans le guide ?")
    assert result.status == "answered"
    assert "Disponibilité actuelle non vérifiée" in result.message
    assert result.citations[0].fragment_id == source.fragment_id
    retrieve.assert_called_once()
    business.audit.assert_not_called()


def test_rag_disabled_during_catalogue_call_is_skipped_in_json_and_sse(business, monkeypatch):
    state = AgentState()
    published = business.admission_api.return_value
    monkeypatch.setattr(configuration, "read_configuration", lambda _: state)

    def during_catalogue(*_):
        nonlocal state
        state = AgentState(sources={"rag_documents": False})
        return published

    monkeypatch.setattr(catalog, "published_requirements", during_catalogue)
    seen, retrieve = stub_pipeline(monkeypatch, "", [brochure()])
    api = client(monkeypatch, business.db, owner=SimpleNamespace(id=uuid4()))
    conversation = uuid4()

    response = api.post("/chat", json={"conversation_id": str(conversation), "message": MIXED})
    state = AgentState()
    stream = api.post(f"/sessions/{conversation}/messages", json={"message": MIXED})

    result = response.json()
    assert response.status_code == 200 and streamed(stream)["final"] == result
    assert result["status"] == "answered" and "documents est désactivée" in result["message"]
    assert "12/20" in result["message"]
    assert [item["source_url"] for item in result["citations"]] == ["https://iit.tn/admissions"]
    assert not seen
    retrieve.assert_not_called()


def independent_document_pipeline(monkeypatch):
    source = replace(
        brochure(), document_title="Licence en gestion", source_url="https://isb.tn/guide/"
    )
    _, retrieve = stub_pipeline(
        monkeypatch, "Le dossier comprend une copie de la carte d’identité [1].", [source]
    )
    return source, retrieve


def assert_isb_scope(retrieve, program_id=None):
    for call in retrieve.call_args_list:
        _, _, question, history, intent, schools = call.args
        assert schools == ["ISB"] and intent == "documents" and not history
        assert "gestion" in question and "informatique" not in question and "IIT" not in question
        assert call.kwargs.get("program_id") == program_id
        assert ("program_id" in call.kwargs) == (program_id is not None)
    assert retrieve.called


def test_unique_iit_catalogue_result_does_not_scope_the_isb_document_question(
    business, monkeypatch
):
    listing = Mock(return_value=([business.program], 1))
    monkeypatch.setattr(catalog, "list_programs", listing)
    source, retrieve = independent_document_pipeline(monkeypatch)

    result = answer(business.db, f"{IIT} {ISB_DOCUMENT}")

    assert_isb_scope(retrieve)
    assert listing.call_args.args[1].institution == "IIT"
    assert "Licence en informatique" in result.message
    assert [(item.fragment_id, item.source_url) for item in result.citations] == [
        (source.fragment_id, source.source_url),
        (None, None),
    ]
    assert result.citations[0].document_version == source.document_version


def test_two_catalogue_queries_keep_independent_filters_and_one_reservation(business, monkeypatch):
    school = SimpleNamespace(id=uuid4(), code="ISB", name="International School of Business")
    programme = SimpleNamespace(
        **(
            vars(business.program)
            | {
                "id": uuid4(),
                "institution": school,
                "name": "Licence en gestion",
                "code": "ISB-LIC-GEST",
                "field": "Gestion",
            }
        )
    )
    listing = Mock(side_effect=[([business.program], 1), ([programme], 1)])
    monkeypatch.setattr(catalog, "list_programs", listing)
    _, retrieve = independent_document_pipeline(monkeypatch)

    result = answer(business.db, f"{IIT} {ISB} {ISB_DOCUMENT}")

    assert_isb_scope(retrieve, programme.id)
    assert [(call.args[1].institution, call.args[1].q) for call in listing.call_args_list] == [
        ("IIT", "informatique"),
        ("ISB", "gestion"),
    ]
    assert business.program.name in result.message and programme.name in result.message
    business.audit.return_value.reserve.assert_called_once()


def test_confirmed_same_programme_and_school_keep_the_programme_filter(business, monkeypatch):
    monkeypatch.setattr(catalog, "list_programs", Mock(return_value=([business.program], 1)))
    _, retrieve = stub_pipeline(monkeypatch, "", [brochure()])
    result = answer(business.db, f"{IIT} Quels documents pour la Licence en informatique à l’IIT ?")
    assert result.status == "answered"
    assert retrieve.call_args.args[-1] == ["IIT"]
    assert retrieve.call_args.kwargs["program_id"] == business.program.id


def test_documentary_question_still_runs_when_catalogue_has_no_result(business, monkeypatch):
    monkeypatch.setattr(catalog, "list_programs", Mock(return_value=([], 0)))
    source, retrieve = independent_document_pipeline(monkeypatch)
    result = answer(business.db, f"{IIT} {ISB_DOCUMENT}")
    assert_isb_scope(retrieve)
    assert result.status == "answered" and "introuvable dans le catalogue" in result.message
    assert [item.fragment_id for item in result.citations] == [source.fragment_id]


def test_ambiguous_documentary_school_requests_clarification_without_search(business, monkeypatch):
    monkeypatch.setattr(catalog, "list_programs", Mock(return_value=([business.program], 1)))
    _, retrieve = stub_pipeline(monkeypatch, "")
    result = answer(
        business.db, f"{IIT} Quels documents pour la Licence en gestion à l’IIT ou à l’ISB ?"
    )
    retrieve.assert_not_called()
    assert "?" in result.message
    assert "Licence en informatique" in result.message


def test_matching_title_does_not_inherit_a_school_from_a_scoped_catalogue_list(
    business, monkeypatch
):
    monkeypatch.setattr(catalog, "list_programs", Mock(return_value=([business.program], 1)))
    _, retrieve = stub_pipeline(monkeypatch, "")
    result = answer(business.db, f"{IIT} {DOCUMENT}")
    assert "?" in result.message and "Licence en informatique" in result.message
    retrieve.assert_not_called()


def test_independent_scope_is_the_same_for_json_and_sse(business, monkeypatch):
    monkeypatch.setattr(catalog, "list_programs", Mock(return_value=([business.program], 1)))
    source, retrieve = independent_document_pipeline(monkeypatch)
    api = client(monkeypatch, business.db, owner=SimpleNamespace(id=uuid4()))
    conversation = uuid4()
    question = f"{IIT} {ISB_DOCUMENT}"
    response = api.post("/chat", json={"conversation_id": str(conversation), "message": question})
    stream = api.post(f"/sessions/{conversation}/messages", json={"message": question})
    assert response.status_code == 200 and streamed(stream)["final"] == response.json()
    assert retrieve.call_count == 2
    assert_isb_scope(retrieve)
    assert response.json()["citations"][0]["source_url"] == source.source_url


def test_independent_filter_reaches_the_existing_rag_search(business, monkeypatch):
    iit_id, isb_id = uuid4(), uuid4()
    business.db.execute.return_value = [(iit_id, "IIT"), (isb_id, "ISB")]
    search = Mock(return_value=[])
    monkeypatch.setattr(answering, "search", search)

    def embed(texts):
        return [[1.0, 0.0] for _ in texts]

    answering._retrieve(business.db, embed, ISB_DOCUMENT, (), "documents", ["ISB"])
    assert search.call_args.kwargs["institution_id"] == isb_id
    assert search.call_args.kwargs["program_id"] is None
    answering._retrieve(business.db, embed, ISB_DOCUMENT, (), "documents", ["UNKNOWN"])
    search.assert_called_once()


def test_independent_isb_search_is_skipped_on_rag_disable_during_iit_lookup(business, monkeypatch):
    state = AgentState()
    monkeypatch.setattr(configuration, "read_configuration", lambda _: state)

    def listing(*_args, **_kwargs):
        nonlocal state
        state = AgentState(sources={"rag_documents": False})
        return [business.program], 1

    monkeypatch.setattr(catalog, "list_programs", listing)
    _, retrieve = independent_document_pipeline(monkeypatch)
    result = answer(business.db, f"{IIT} {ISB_DOCUMENT}")
    assert "documents est désactivée" in result.message and business.program.name in result.message
    assert result.status == "answered"
    assert [citation.fragment_id for citation in result.citations] == [None]
    retrieve.assert_not_called()
