"""SA-62 orchestration tests with a local catalogue double and no database migrations."""

import asyncio
import json
from dataclasses import replace
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.agents import configuration, registry
from app.agents.policy import Actor, ToolRateLimited
from app.agents.routing import admission_request
from app.api import visitor
from app.api.rate_limit import window
from app.api.routes import chat
from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.schemas.agent_config import AgentState
from app.schemas.chat import ChatTurn
from app.services import answering, catalog
from app.services.retrieval import Passage

QUESTION = "Quelles sont les conditions d’admission pour la Licence en informatique ?"
DOCUMENT = "Quels documents pour la Licence en informatique ?"
MIXED = f"{QUESTION} {DOCUMENT}"
ARGUMENTS = {"program_query": "Licence en informatique"}


@pytest.fixture(scope="session")
def migrated_database():
    """These tests replace the database boundary; no fixture upgrades the schema."""


@pytest.fixture(autouse=True)
def stub_audit_log(monkeypatch):
    monkeypatch.setattr(registry, "ActionLog", Mock())
    monkeypatch.setattr(configuration, "read_configuration", lambda _: AgentState())


def visitor_actor():
    owner = uuid4()
    return Actor(uuid4(), owner, owner)


@pytest.fixture
def local_catalogue(monkeypatch):
    session = Mock()
    school = SimpleNamespace(code="IIT")
    program = SimpleNamespace(
        id=uuid4(),
        code="IIT-LIC-INFO",
        name="Licence en informatique",
        field="Informatique",
        institution=school,
        admission_is_demo=False,
    )
    session.scalars.return_value = [program]
    requirements = catalog.Requirements(
        ["Mathématiques"],
        Decimal("12"),
        "Admission sur dossier",
        "https://iit.tn/admissions",
        date(2026, 9, 1),
        date(2026, 9, 1),
        date(2027, 8, 31),
    )
    monkeypatch.setattr(catalog, "published_requirements", Mock(return_value=requirements))
    return session, program


def settings():
    return Settings(database_url="postgresql+psycopg://unused/unused", claim_verification=False)


def answer(session, question, history=()):
    return asyncio.run(
        answering.answer(session, settings(), None, question, history, actor=visitor_actor())
    )


def stub_pipeline(monkeypatch, text, passages=()):
    payload = json.dumps({"answer": text, "citations": [1], "grounded": True})

    async def reply(_settings, _question, _history, _summary, context):
        seen.append(context)
        return payload

    async def stream_reply(*args):
        yield await reply(*args)

    seen = []
    retrieve = Mock(return_value=list(passages))
    monkeypatch.setattr(answering, "_retrieve", retrieve)
    monkeypatch.setattr(answering, "reply", reply)
    monkeypatch.setattr(answering, "stream_reply", stream_reply)
    return seen, retrieve


def document():
    return Passage(
        uuid4(),
        uuid4(),
        "Guide des inscriptions",
        1,
        1,
        None,
        "Le dossier contient une copie de la carte d'identité.",
        1,
        0.95,
        "https://iit.tn/guide/",
    )


def client(monkeypatch, session, *, owner=None, open_conversation=True):
    window.clear()
    app = FastAPI()
    app.include_router(chat.router)
    app.include_router(chat.stream_router)
    app.dependency_overrides.update(
        {
            get_settings: settings,
            get_session: lambda: session,
            chat.get_query_embedder: lambda: None,
        }
    )
    token = str(uuid4())

    def find_owner(_db, cookie, _settings):
        return owner if cookie == token else None

    monkeypatch.setattr(visitor, "find_active_visitor", find_owner)
    if open_conversation:
        monkeypatch.setattr(
            chat,
            "_open",
            lambda _db, _settings, candidate, conversation_id, _message: (
                SimpleNamespace(id=conversation_id, candidate_id=candidate.id),
                [],
                None,
            ),
        )
    monkeypatch.setattr(
        chat,
        "_record",
        lambda _db, config, _visitor, _conv, result, _q: chat._response(result, config),
    )
    cookies = {settings().session_cookie_name: token} if owner is not None else None
    return TestClient(app, cookies=cookies)


def request_both(api, question=QUESTION, *, conversation=None):
    conversation = conversation or uuid4()
    response = api.post("/chat", json={"conversation_id": str(conversation), "message": question})
    stream = api.post(f"/sessions/{conversation}/messages", json={"message": question})
    return response, stream, conversation


def streamed(response):
    return {
        kind.removeprefix("event: "): json.loads(data.removeprefix("data: "))
        for kind, data in (block.splitlines() for block in response.text.strip().split("\n\n"))
    }


def test_general_question_uses_no_tool(local_catalogue):
    session, _ = local_catalogue
    assert answer(session, "Bonjour").status == "smalltalk"
    session.scalars.assert_not_called()


def test_backend_selects_admission_with_literal_programme():
    selected = admission_request(QUESTION)
    assert selected.name == registry.ADMISSION_TOOL
    assert selected.arguments == ARGUMENTS


def test_mixed_request_accepts_a_shared_programme_name():
    selected = admission_request(
        "Quelles sont les conditions d’admission et les pièces pour la Licence en informatique ?"
    )
    assert selected.arguments == ARGUMENTS
    assert selected.document_question.startswith("les pièces")


@pytest.mark.parametrize(
    ("name", "arguments", "error"),
    [
        ("write_application", ARGUMENTS, registry.UnknownTool),
        (registry.ADMISSION_TOOL, {"program_query": " "}, ValidationError),
        (registry.ADMISSION_TOOL, ARGUMENTS | {"program_id": "invented"}, ValidationError),
    ],
)
def test_registry_rejects_invalid_invocations_before_execution(name, arguments, error):
    session = Mock()
    with pytest.raises(error):
        registry.TurnTools(session).execute(name, arguments)
    session.scalars.assert_not_called()


def test_recognized_tool_can_be_unavailable(local_catalogue, monkeypatch):
    session, _ = local_catalogue
    monkeypatch.setattr(registry, "ALLOWED_TOOLS", frozenset())
    assert answer(session, QUESTION).guard == "tool_unavailable"
    session.scalars.assert_not_called()


def test_technical_error_is_translated_by_both_routes(local_catalogue, monkeypatch):
    session, _ = local_catalogue
    session.scalars.side_effect = SQLAlchemyError("offline")
    failed = Mock()
    monkeypatch.setattr(chat, "_failed", failed)
    api = client(monkeypatch, session, owner=SimpleNamespace(id=uuid4()))
    response, stream, _ = request_both(api)
    error = streamed(stream)["error"]
    assert response.status_code == error["status"] == 503
    assert response.json()["detail"] == error["message"]
    assert error["message"] == "Le catalogue est temporairement indisponible."
    assert session.rollback.call_count == 2
    assert [call.args[-1] for call in failed.call_args_list] == ["tool_error", "tool_error"]


def test_verified_tool_result_preserves_provenance_without_generation(local_catalogue, monkeypatch):
    session, _ = local_catalogue
    seen, retrieve = stub_pipeline(monkeypatch, "La moyenne minimale au bac est de 12/20 [1].")
    result = answer(session, QUESTION)
    retrieve.assert_not_called()
    assert not seen
    assert "12/20" in result.message and result.status == "answered"
    assert result.citations[0].source_url == "https://iit.tn/admissions"
    assert "01/09/2026" in result.citations[0].document_title
    assert "31/08/2027" in result.passages[0].section_title
    session.scalars.assert_called_once()


def test_unpublished_requirements_do_not_trigger_generation(local_catalogue, monkeypatch):
    session, _ = local_catalogue
    monkeypatch.setattr(catalog, "published_requirements", Mock(return_value=None))
    seen, retrieve = stub_pipeline(monkeypatch, "")
    assert answer(session, QUESTION).guard == "not_published"
    assert not seen
    retrieve.assert_not_called()


def test_an_invented_mark_from_the_model_cannot_replace_verified_facts(
    local_catalogue, monkeypatch
):
    session, _ = local_catalogue
    stub_pipeline(monkeypatch, "La moyenne minimale au bac est de 16/20 [1].")
    result = answer(session, QUESTION)
    assert result.status == "answered"
    assert "12/20" in result.message and "16/20" not in result.message
    assert result.citations[0].source_url == "https://iit.tn/admissions"


def test_partial_and_identical_names_request_explicit_clarification(local_catalogue):
    session, program = local_catalogue
    session.scalars.return_value.append(
        SimpleNamespace(
            **(vars(program) | {"code": "ISB-LIC-INFO", "institution": SimpleNamespace(code="ISB")})
        )
    )
    for question in (QUESTION, "Prérequis pour informatique ?"):
        result = answer(session, question)
        assert result.status == "clarification"
        assert "IIT-LIC-INFO" in result.message and "ISB-LIC-INFO" in result.message
    catalog.published_requirements.assert_not_called()


def test_unknown_programme_is_distinct_from_missing_publication(local_catalogue):
    session, _ = local_catalogue
    result = answer(session, "Prérequis pour IIT-LIC-INCONNUE ?")
    assert result.guard == "not_found" and not result.citations
    catalog.published_requirements.assert_not_called()


def test_candidate_can_select_one_of_the_codes_offered(local_catalogue, monkeypatch):
    session, program = local_catalogue
    stub_pipeline(monkeypatch, "La moyenne minimale au bac est de 12/20 [1].")
    first_question = "Prérequis pour informatique ?"
    first = answer(session, first_question)
    history = (
        ChatTurn(role="user", content=first_question),
        ChatTurn(role="assistant", content=first.message),
    )
    result = answer(session, program.code, history)
    assert first.status == "clarification"
    assert result.status == "answered" and "12/20" in result.message
    assert session.scalars.call_count == 2


def test_documentary_question_preserves_rag_path(local_catalogue, monkeypatch):
    session, _ = local_catalogue
    source = document()
    _, retrieve = stub_pipeline(
        monkeypatch, "Fournissez une copie de la carte d'identité [1].", [source]
    )
    result = answer(session, DOCUMENT)
    assert result.citations[0].fragment_id == source.fragment_id
    retrieve.assert_called_once()
    session.scalars.assert_not_called()


def test_mixed_request_scopes_rag_and_cites_both_sources(local_catalogue, monkeypatch):
    session, program = local_catalogue
    source = document()
    _, retrieve = stub_pipeline(
        monkeypatch, "Fournissez une copie de la carte d'identité [1].", [source]
    )
    result = answer(session, MIXED)
    assert [citation.fragment_id for citation in result.citations] == [source.fragment_id, None]
    assert "12/20" in result.message and "identité" in result.message
    assert retrieve.call_args.kwargs["program_id"] == program.id
    assert retrieve.call_args.args[-1] == ["IIT"]
    session.scalars.assert_called_once()


def test_mixed_request_keeps_document_when_conditions_are_unpublished(local_catalogue, monkeypatch):
    session, _ = local_catalogue
    source = document()
    monkeypatch.setattr(catalog, "published_requirements", Mock(return_value=None))
    stub_pipeline(monkeypatch, "Fournissez une copie de la carte d'identité [1].", [source])

    result = answer(session, MIXED)

    assert result.status == "answered"
    assert [citation.fragment_id for citation in result.citations] == [source.fragment_id]
    assert "ne sont pas publiées" in result.message


def test_json_and_sse_expose_the_same_checked_sources(local_catalogue, monkeypatch):
    session, _ = local_catalogue
    stub_pipeline(monkeypatch, "La moyenne minimale au bac est de 12/20 [1].")
    api = client(monkeypatch, session, owner=SimpleNamespace(id=uuid4()))
    response, stream, _ = request_both(api)
    assert response.status_code == stream.status_code == 200
    assert "delta" not in streamed(stream)
    assert response.json() == streamed(stream)["final"]


@pytest.mark.parametrize(
    ("status", "expected_message"),
    [
        ("not_found", "introuvable dans le catalogue publié"),
        ("not_published", "ne sont pas publiées"),
        ("no_data", "aucune information exploitable"),
    ],
)
def test_missing_catalogue_states_match_in_json_and_sse(
    local_catalogue, monkeypatch, status, expected_message
):
    session, _ = local_catalogue
    question = QUESTION
    if status == "not_found":
        question = "Prérequis pour IIT-LIC-INCONNUE ?"
    elif status == "not_published":
        catalog.published_requirements.return_value = None
    else:
        catalog.published_requirements.return_value = replace(
            catalog.published_requirements.return_value,
            bac_sections=[],
            min_bac_average=None,
            prerequisites="  ",
        )
    seen, retrieve = stub_pipeline(monkeypatch, "La moyenne minimale au bac est de 16/20 [1].")
    assert answer(session, question).guard == status
    api = client(monkeypatch, session, owner=SimpleNamespace(id=uuid4()))
    response, stream, _ = request_both(api, question)
    assert response.status_code == stream.status_code == 200
    payload = response.json()
    assert payload == streamed(stream)["final"]
    assert expected_message in payload["message"]
    assert not payload["citations"]
    assert not seen
    retrieve.assert_not_called()


def test_chat_routes_require_authentication(local_catalogue, monkeypatch):
    session, _ = local_catalogue
    response, stream, _ = request_both(client(monkeypatch, session, open_conversation=False))
    assert response.status_code == stream.status_code == 401
    session.scalar.assert_not_called()
    session.scalars.assert_not_called()


@pytest.mark.parametrize("owns_conversation", [True, False])
def test_chat_routes_scope_conversation_to_owner(local_catalogue, monkeypatch, owns_conversation):
    session, _ = local_catalogue
    owner = SimpleNamespace(id=uuid4())
    conversation = SimpleNamespace(
        id=uuid4(),
        candidate_id=owner.id if owns_conversation else uuid4(),
    )

    def find_conversation(statement):
        params = set(statement.compile().params.values())
        assert params == {conversation.id, owner.id}
        if conversation.candidate_id == owner.id:
            return conversation
        return None

    session.scalar.side_effect = find_conversation
    monkeypatch.setattr(chat, "get_context", lambda *_: {"messages": [], "summary": None})
    add_message = Mock()
    monkeypatch.setattr(chat, "add_message", add_message)
    stub_pipeline(monkeypatch, "La moyenne minimale au bac est de 12/20 [1].")
    api = client(monkeypatch, session, owner=owner, open_conversation=False)
    response, stream, _ = request_both(api, conversation=conversation.id)
    assert session.scalar.call_count == 2
    if owns_conversation:
        assert response.status_code == stream.status_code == 200
        assert response.json() == streamed(stream)["final"]
        assert response.json()["citations"]
        assert add_message.call_count == 2
    else:
        assert response.status_code == stream.status_code == 404
        add_message.assert_not_called()
        session.scalars.assert_not_called()


def test_call_budget_is_consumed_after_one_tool_call(local_catalogue):
    session, _ = local_catalogue
    runner = registry.TurnTools(session, visitor_actor())
    assert runner.execute(registry.ADMISSION_TOOL, ARGUMENTS).status == "verified"
    with pytest.raises(ToolRateLimited):
        runner.execute(registry.ADMISSION_TOOL, ARGUMENTS)
    session.scalars.assert_called_once()
