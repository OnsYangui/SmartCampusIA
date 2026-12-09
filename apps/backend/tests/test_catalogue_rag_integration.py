"""Regression coverage for catalogue authority and a mid-turn RAG switch."""

from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.agents import configuration
from app.api.routes import chat
from app.schemas.agent_config import AgentState
from app.services import catalog, knowledge
from app.services.retrieval import Passage
from tests.test_agent_tools import MIXED, answer, client, streamed, stub_pipeline
from tests.test_catalogue_tools import business as business

LISTING = "Quelles filières en informatique ?"
DOCUMENT = "Quels documents pour la Licence en informatique ?"
AVAILABLE = "Proposez-vous une Licence en informatique ?"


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
    api = client(monkeypatch, business.db)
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
    api = client(monkeypatch, business.db)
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
