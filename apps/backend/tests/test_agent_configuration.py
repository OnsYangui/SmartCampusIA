"""SA-67 permissions and runtime configuration using the real API and register."""

from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.agents import configuration, registry
from app.agents.policy import ToolPermissionDenied, ToolRateLimited
from app.api.cookies import ACCESS_COOKIE, CSRF_HEADER
from app.api.errors import register_error_handlers
from app.api.routes import agent_config, chat
from app.core.config import get_settings
from app.core.db import get_session
from app.core.security import ACADEMIC_MANAGER, ADMIN, CANDIDATE, Principal
from app.core.tokens import create_access_token, csrf_token_for
from tests.test_agent_tools import (
    ARGUMENTS,
    MIXED,
    QUESTION,
    answer,
    client,
    settings,
    streamed,
    stub_pipeline,
    visitor_actor,
)

ROOT = "/manage/agent"


@pytest.fixture(scope="session")
def migrated_database():
    """These tests drive the real handlers with an isolated append-only audit double."""


class AuditStore:
    def __init__(self):
        self.records = []
        self.lock_count = 0
        self.session = Mock()
        self.session.execute.side_effect = self.execute
        self.session.add.side_effect = self.records.append

    def execute(self, statement):
        sql = str(statement)
        if "pg_advisory_xact_lock" in sql:
            self.lock_count += 1
            return Mock()
        assert "audit_logs" in sql and "ORDER BY" in sql and "LIMIT" in sql
        assert "actor_user_id IS NOT NULL" in sql
        latest = max(self.records, key=lambda entry: entry.details["revision"], default=None)
        record = (latest.details,) if latest else None
        return Mock(one_or_none=Mock(return_value=record))


@pytest.fixture
def store(monkeypatch):
    store = AuditStore()
    monkeypatch.setattr(registry, "ActionLog", Mock())
    return store


def staff_client(store, role=None, *, csrf=True, active=True):
    app = FastAPI()
    app.include_router(agent_config.router)
    register_error_handlers(app)
    config = settings()
    app.dependency_overrides[get_settings] = lambda: config
    app.dependency_overrides[get_session] = lambda: store.session
    api = TestClient(app)
    if role is None:
        return api, None
    institution_id = uuid4() if role == ACADEMIC_MANAGER else None
    principal = Principal(uuid4(), role, institution_id)
    store.session.get.return_value = SimpleNamespace(
        role=role,
        institution_id=institution_id,
        is_active=active,
    )
    session_id = "agent-test"
    api.cookies.set(ACCESS_COOKIE, create_access_token(config, principal, session_id))
    if csrf:
        api.headers[CSRF_HEADER] = csrf_token_for(config, session_id)
    return api, principal


def lookup(items, name):
    return next(item for item in items if item["id"] == name)


def test_staff_read_configuration_and_predefined_sources_and_tools(store):
    api, _ = staff_client(store, ACADEMIC_MANAGER)
    response = api.get(f"{ROOT}/configuration")
    assert response.status_code == 200
    state = response.json()
    assert state["revision"] == 0 and state["enabled"] is True and state["updated_by"] is None
    tools = api.get(f"{ROOT}/tools").json()
    sources = api.get(f"{ROOT}/sources").json()
    assert tools == state["tools"] and sources == state["sources"]
    assert {item["id"] for item in tools} == set(registry.TOOLS)
    assert {item["id"] for item in sources} == set(configuration.SOURCES)
    admission = lookup(tools, registry.ADMISSION_TOOL)
    assert admission["roles"] == ["visitor"] and admission["read_only"] is True
    assert admission["source_ids"] == ["catalogue", "admission"]
    assert admission["arguments_schema"]["additionalProperties"] is False


def test_admin_can_disable_and_enable_with_revision_and_author_attribution(store):
    api, principal = staff_client(store, ADMIN)
    endpoint = f"{ROOT}/tools/{registry.ADMISSION_TOOL}"
    disabled = api.patch(endpoint, json={"revision": 0, "enabled": False})
    assert disabled.status_code == 200
    tool = lookup(disabled.json()["tools"], registry.ADMISSION_TOOL)
    assert tool["enabled"] is False and tool["available"] is False
    assert tool["updated_by"] == str(principal.user_id) and tool["updated_at"]
    assert api.patch(endpoint, json={"revision": 0, "enabled": True}).status_code == 409
    assert api.patch(endpoint, json={"revision": 1, "enabled": True}).status_code == 200
    state = api.get(f"{ROOT}/configuration").json()
    assert state["revision"] == 2 and lookup(state["tools"], registry.ADMISSION_TOOL)["available"]
    assert [entry.actor_user_id for entry in store.records] == [principal.user_id] * 2
    assert [entry.details["tools"][registry.ADMISSION_TOOL] for entry in store.records] == [
        False,
        True,
    ]


def test_global_patch_is_atomic_and_noop_creates_no_audit_event(store):
    api, _ = staff_client(store, ADMIN)
    endpoint = f"{ROOT}/configuration"
    response = api.patch(
        endpoint,
        json={
            "revision": 0,
            "enabled": False,
            "audiences": [],
            "tools": {registry.ADMISSION_TOOL: False},
            "sources": {"rag_documents": False},
        },
    )
    assert response.status_code == 200
    state = response.json()
    assert state["revision"] == 1 and state["enabled"] is False and state["audiences"] == []
    response = api.patch(endpoint, json={"revision": 1, "enabled": False})
    assert response.json()["revision"] == 1 and len(store.records) == 1
    assert api.patch(endpoint, json={"revision": 1, "enabled": True}).status_code == 422
    assert len(store.records) == 1


@pytest.mark.parametrize(
    ("role", "csrf", "active", "read_status", "write_status"),
    [
        (None, False, True, 401, 401),
        (CANDIDATE, True, True, 403, 403),
        (ACADEMIC_MANAGER, True, True, 200, 403),
        (ADMIN, False, True, 200, 403),
        (ADMIN, True, False, 403, 403),
    ],
)
def test_permissions_include_csrf_and_current_account(
    store, role, csrf, active, read_status, write_status
):
    api, _ = staff_client(store, role, csrf=csrf, active=active)
    assert api.get(f"{ROOT}/configuration").status_code == read_status
    assert (
        api.patch(
            f"{ROOT}/configuration",
            json={"revision": 0, "enabled": False},
        ).status_code
        == write_status
    )
    assert not store.records


@pytest.mark.parametrize(
    "payload",
    [
        {"revision": 0, "sources": {"https://example.org/custom": True}},
        {"revision": 0, "tools": {"arbitrary_handler": True}},
        {"revision": 0, "enabled": "false"},
        {"revision": 0, "enabled": None},
        {"revision": 0, "audiences": ["root"]},
        {"revision": 0, "audiences": ["visitor", "visitor"]},
        {"revision": 0, "audiences": []},
        {"revision": 0, "url": "https://example.org"},
        {"revision": 0, "roles": ["admin"]},
        {"revision": 0},
    ],
)
def test_invalid_configurations_do_not_write(store, payload):
    api, _ = staff_client(store, ADMIN)
    assert api.patch(f"{ROOT}/configuration", json=payload).status_code == 422
    assert not store.records


def test_unknown_tool_is_rejected_by_api_and_registry(store):
    api, _ = staff_client(store, ADMIN)
    assert (
        api.patch(f"{ROOT}/tools/unknown_tool", json={"revision": 0, "enabled": True}).status_code
        == 404
    )
    with pytest.raises(registry.UnknownTool):
        registry.TurnTools(store.session, visitor_actor()).execute("unknown_tool", {})
    assert not store.records


@pytest.mark.parametrize("switch", ["tools", "sources"])
def test_hot_disable_prevents_execution_before_quota_and_hot_enable_restores_it(
    store, monkeypatch, switch
):
    entry = registry.ADMISSION_TOOL if switch == "tools" else "admission"
    api, _ = staff_client(store, ADMIN)
    endpoint = f"{ROOT}/{switch}/{entry}"
    name = registry.ADMISSION_TOOL
    original = registry.TOOLS[name]
    handler = Mock(return_value="official")
    from dataclasses import replace

    monkeypatch.setitem(registry.TOOLS, name, replace(original, handler=handler))
    actor = visitor_actor()
    pending_turn = registry.TurnTools(store.session, actor)
    assert api.patch(endpoint, json={"revision": 0, "enabled": False}).status_code == 200
    with pytest.raises(registry.ToolUnavailable):
        pending_turn.execute(name, ARGUMENTS)
    handler.assert_not_called()
    registry.ActionLog.assert_not_called()
    assert api.patch(endpoint, json={"revision": 1, "enabled": True}).status_code == 200
    assert pending_turn.execute(name, ARGUMENTS) == "official"
    registry.ActionLog.return_value.reserve.assert_called_once()


def test_composite_only_requires_sources_its_validated_arguments_use(store, monkeypatch):
    from dataclasses import replace

    api, _ = staff_client(store, ADMIN)
    assert (
        api.patch(f"{ROOT}/sources/fees", json={"revision": 0, "enabled": False}).status_code == 200
    )
    name = registry.CONSULT_TOOL
    handler = Mock()
    monkeypatch.setitem(registry.TOOLS, name, replace(registry.TOOLS[name], handler=handler))
    session = store.session
    registry.TurnTools(session, visitor_actor()).execute(
        name,
        ARGUMENTS | {"sections": ["program", "admission"]},
    )
    with pytest.raises(registry.ToolUnavailable):
        registry.TurnTools(session, visitor_actor()).execute(
            name,
            ARGUMENTS | {"sections": ["program", "fees"]},
        )
    handler.assert_called_once()


def test_config_never_replaces_sa63_permissions_or_quotas(store):
    with pytest.raises(ToolPermissionDenied):
        registry.TurnTools(store.session).execute(registry.ADMISSION_TOOL, ARGUMENTS)
    registry.ActionLog.return_value.reserve.side_effect = ToolRateLimited
    with pytest.raises(ToolRateLimited):
        registry.TurnTools(store.session, visitor_actor()).execute(
            registry.ADMISSION_TOOL, ARGUMENTS
        )
    registry.ActionLog.return_value.reserve.assert_called_once()
    store.session.scalars.assert_not_called()


@pytest.mark.parametrize(
    ("flag", "question"),
    [
        ("agent_disabled", "Bonjour"),
        ("source_disabled", "Quels documents pour la Licence en informatique ?"),
        ("source_disabled", "Procédure d’admission en informatique ?"),
        ("tool_unavailable", QUESTION),
    ],
)
def test_chat_json_and_sse_enforce_current_switches(store, monkeypatch, flag, question):
    admin, _ = staff_client(store, ADMIN)
    if flag == "agent_disabled":
        admin.patch(
            f"{ROOT}/configuration", json={"revision": 0, "enabled": False}
        ).raise_for_status()
    elif flag == "source_disabled":
        source = "admission" if "Procédure" in question else "rag_documents"
        admin.patch(
            f"{ROOT}/sources/{source}", json={"revision": 0, "enabled": False}
        ).raise_for_status()
    else:
        admin.patch(
            f"{ROOT}/tools/{registry.ADMISSION_TOOL}", json={"revision": 0, "enabled": False}
        ).raise_for_status()
    seen, retrieve = stub_pipeline(monkeypatch, "")
    assert answer(store.session, question).guard == flag
    api = client(monkeypatch, store.session, owner=SimpleNamespace(id=uuid4()))
    conversation = uuid4()
    result = api.post("/chat", json={"conversation_id": str(conversation), "message": question})
    stream = api.post(f"/sessions/{conversation}/messages", json={"message": question})
    assert result.status_code == 200 and streamed(stream)["final"] == result.json()
    assert result.json()["status"] == "no_evidence"
    assert not seen
    retrieve.assert_not_called()
    store.session.scalars.assert_not_called()


def test_mixed_question_keeps_authorized_catalogue_when_rag_is_disabled(store, monkeypatch):
    from dataclasses import replace

    from app.agents.tools.programs import CatalogueResult, ResolvedProgram
    from app.services.retrieval import Passage

    admin, _ = staff_client(store, ADMIN)
    admin.patch(
        f"{ROOT}/sources/rag_documents", json={"revision": 0, "enabled": False}
    ).raise_for_status()
    program = ResolvedProgram(
        id=uuid4(),
        code="IIT-LIC-INFO",
        name="Licence en informatique",
        institution_code="IIT",
    )
    proof = Passage(
        None,
        None,
        "Catalogue officiel",
        0,
        None,
        None,
        "Admission sur dossier",
        1,
        None,
        "https://iit.tn/admission",
    )
    handler = Mock(return_value=CatalogueResult(status="verified", program=program, evidence=proof))
    name = registry.ADMISSION_TOOL
    monkeypatch.setitem(registry.TOOLS, name, replace(registry.TOOLS[name], handler=handler))
    _, retrieve = stub_pipeline(monkeypatch, "")
    result = answer(store.session, MIXED)
    assert result.status == "answered"
    assert (
        "documents est désactivée" in result.message and "Admission sur dossier" in result.message
    )
    assert result.citations[0].source_url == proof.source_url
    retrieve.assert_not_called()


def test_config_read_failure_is_fail_closed_in_chat_and_admin_api(store, monkeypatch):
    admin, _ = staff_client(store, ADMIN)
    api = client(monkeypatch, store.session, owner=SimpleNamespace(id=uuid4()))
    monkeypatch.setattr(chat, "_failed", Mock())
    store.session.execute.side_effect = SQLAlchemyError("database unavailable")
    assert admin.get(f"{ROOT}/configuration").status_code == 503
    conversation = uuid4()
    response = api.post("/chat", json={"conversation_id": str(conversation), "message": QUESTION})
    stream = api.post(f"/sessions/{conversation}/messages", json={"message": QUESTION})
    assert response.status_code == streamed(stream)["error"]["status"] == 503
    store.session.scalars.assert_not_called()
