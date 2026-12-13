"""SA-63 tests run with an isolated audit-log double and no migrations or business writes."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from pydantic import BaseModel, ConfigDict
from sqlalchemy.dialects.postgresql.dml import Insert
from sqlalchemy.exc import SQLAlchemyError

from app.agents import action_log, configuration, registry
from app.agents.action_log import ExplicitApproval
from app.agents.policy import (
    Actor,
    ConfirmationExpired,
    ConfirmationInvalid,
    ConfirmationRequired,
    ConfirmationReused,
    Resource,
    ToolPermissionDenied,
    ToolRateLimited,
)
from app.api.routes import chat
from app.core.security import ACADEMIC_MANAGER, CANDIDATE, Principal
from app.schemas.agent_config import AgentState
from tests.test_agent_tools import ARGUMENTS, QUESTION, client, streamed, visitor_actor


@pytest.fixture(scope="session")
def migrated_database():
    """All storage here is isolated from PostgreSQL."""


@pytest.fixture(autouse=True)
def default_configuration(monkeypatch):
    monkeypatch.setattr(configuration, "read_configuration", lambda _: AgentState())


class WriteArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resource_id: UUID
    value: str


class AuditDouble:
    def __init__(self):
        self.now = datetime(2026, 12, 9, tzinfo=UTC)
        self.entries = []
        self.sessions = 0
        self.locks = []

    def open(self, _bind):
        self.sessions += 1
        db = Mock()
        db.__enter__ = Mock(return_value=db)
        db.__exit__ = Mock(return_value=False)
        db.begin.return_value = db
        db.execute.side_effect = self.lock
        db.get.side_effect = lambda _model, key: next(
            (entry for entry in self.entries if entry.id == key), None
        )
        db.add.side_effect = self.entries.append
        db.scalar.side_effect = self.scalar
        db.scalars.side_effect = self.recent
        return db

    def lock(self, query):
        assert "pg_advisory_xact_lock" in str(query)
        self.locks.append(next(iter(query.compile().params.values())))

    def recent(self, query):
        params = query.compile().params
        values = [
            item.details
            for item in self.entries
            if item.entity_type == params["entity_type_1"]
            and item.entity_id == params["entity_id_1"]
            and item.action == params["action_1"]
            and item.created_at > params["created_at_1"]
        ]
        return Mock(all=Mock(return_value=values[: action_log.PER_CONVERSATION]))

    def scalar(self, query):
        if isinstance(query, Insert):
            assert "ON CONFLICT (id) DO NOTHING" in str(query.compile())
            params = query.compile().params
            identifier = params["id"]
            if any(item.id == identifier for item in self.entries):
                return None
            self.entries.append(SimpleNamespace(created_at=self.now, **params))
            return identifier
        assert "clock_timestamp" in str(query)
        return self.now


@pytest.fixture
def audit(monkeypatch):
    audit = AuditDouble()
    monkeypatch.setattr(action_log, "Session", audit.open)
    return audit


@pytest.fixture
def write_tool(monkeypatch, audit):
    db = Mock()
    user = uuid4()
    resource = Resource(uuid4(), uuid4(), user)
    principal = Principal(user, CANDIDATE, None)
    db.get.return_value = SimpleNamespace(is_active=True, role=CANDIDATE, institution_id=None)
    actor = Actor(uuid4(), principal=principal)
    handler = Mock(return_value="test only")
    lookup = Mock(return_value=resource)
    tool = registry.Tool(
        WriteArguments,
        handler,
        frozenset({CANDIDATE, ACADEMIC_MANAGER}),
        lookup,
        "Enregistrer la valeur de démonstration",
    )
    monkeypatch.setitem(registry.TOOLS, "test_write", tool)
    monkeypatch.setitem(registry.TOOLS, "test_other", tool)
    monkeypatch.setattr(
        registry, "ALLOWED_TOOLS", registry.ALLOWED_TOOLS | {"test_write", "test_other"}
    )
    return SimpleNamespace(
        db=db,
        actor=actor,
        resource=resource,
        handler=handler,
        lookup=lookup,
        args={"resource_id": resource.id, "value": "démo"},
    )


def test_public_read_requires_an_authenticated_conversation(audit, monkeypatch):
    db = Mock()
    handler = Mock(return_value="official")
    monkeypatch.setitem(
        registry.TOOLS,
        registry.ADMISSION_TOOL,
        registry.Tool(registry.AdmissionArguments, handler, frozenset({"visitor"})),
    )
    actor = visitor_actor()
    assert registry.TurnTools(db, actor).execute(registry.ADMISSION_TOOL, ARGUMENTS) == "official"
    for invalid in (None, Actor(actor.conversation_id, actor.visitor_id, uuid4())):
        with pytest.raises(ToolPermissionDenied):
            registry.TurnTools(db, invalid).execute(registry.ADMISSION_TOOL, ARGUMENTS)
    handler.assert_called_once()


def test_current_role_and_resource_scope_are_checked(write_tool):
    data = write_tool
    with pytest.raises(ToolPermissionDenied):
        registry.TurnTools(data.db, visitor_actor()).preview("test_write", data.args)
    data.db.get.return_value.is_active = False
    with pytest.raises(ToolPermissionDenied):
        registry.TurnTools(data.db, data.actor).preview("test_write", data.args)
    data.db.get.return_value = SimpleNamespace(
        is_active=True, role=ACADEMIC_MANAGER, institution_id=uuid4()
    )
    actor = Actor(
        data.actor.conversation_id,
        principal=Principal(
            data.actor.principal.user_id, ACADEMIC_MANAGER, data.db.get.return_value.institution_id
        ),
    )
    with pytest.raises(ToolPermissionDenied):
        registry.TurnTools(data.db, actor).preview("test_write", data.args)
    data.handler.assert_not_called()


def test_repeat_and_turn_limits_share_a_conversation_across_runners(audit, monkeypatch):
    db = Mock()
    actor = visitor_actor()
    handler = Mock()
    monkeypatch.setitem(
        registry.TOOLS,
        registry.ADMISSION_TOOL,
        registry.Tool(registry.AdmissionArguments, handler, frozenset({"visitor"})),
    )
    runner = registry.TurnTools(db, actor)
    runner.execute(registry.ADMISSION_TOOL, ARGUMENTS)
    with pytest.raises(ToolRateLimited):
        runner.execute(registry.ADMISSION_TOOL, ARGUMENTS)
    for _ in range(2):
        registry.TurnTools(db, actor).execute(registry.ADMISSION_TOOL, ARGUMENTS)
    with pytest.raises(ToolRateLimited):
        registry.TurnTools(db, actor).execute(registry.ADMISSION_TOOL, ARGUMENTS)
    for index in range(3):
        registry.TurnTools(db, actor).execute(
            registry.ADMISSION_TOOL, {"program_query": f"Programme {index}"}
        )
    with pytest.raises(ToolRateLimited):
        registry.TurnTools(db, actor).execute(
            registry.ADMISSION_TOOL, {"program_query": "Autre programme"}
        )
    assert len(set(audit.locks)) == 1
    assert handler.call_count == audit.sessions - 2 == 6
    audit.now += timedelta(seconds=60)
    registry.TurnTools(db, actor).execute(registry.ADMISSION_TOOL, ARGUMENTS)
    assert handler.call_count == 7


def test_write_rejects_absent_approval_and_accepts_explicit_approval_once(write_tool):
    data = write_tool
    preview = registry.TurnTools(data.db, data.actor).preview("test_write", data.args)
    assert preview.parameters["value"] == "démo"
    assert preview.resource_id == data.resource.id and "démonstration" in preview.action
    for approval in (None, ExplicitApproval(preview.id, False)):
        with pytest.raises(ConfirmationRequired):
            registry.TurnTools(data.db, data.actor).execute(
                "test_write", data.args, approval=approval
            )
    data.handler.assert_not_called()
    approval = ExplicitApproval(preview.id, True)
    assert (
        registry.TurnTools(data.db, data.actor).execute("test_write", data.args, approval=approval)
        == "test only"
    )
    with pytest.raises(ConfirmationReused):
        registry.TurnTools(data.db, data.actor).execute("test_write", data.args, approval=approval)
    data.handler.assert_called_once()


def test_failed_handler_cannot_reuse_a_confirmation(write_tool):
    data = write_tool
    preview = registry.TurnTools(data.db, data.actor).preview("test_write", data.args)
    approval = ExplicitApproval(preview.id, True)
    data.handler.side_effect = SQLAlchemyError("write failed")
    with pytest.raises(registry.ToolExecutionError):
        registry.TurnTools(data.db, data.actor).execute("test_write", data.args, approval=approval)
    with pytest.raises(ConfirmationReused):
        registry.TurnTools(data.db, data.actor).execute("test_write", data.args, approval=approval)
    data.handler.assert_called_once()


@pytest.mark.parametrize(
    "change", ["expired", "tool", "parameters", "conversation", "resource", "actor"]
)
def test_confirmation_binding_and_expiry(write_tool, audit, change):
    data = write_tool
    preview = registry.TurnTools(data.db, data.actor).preview("test_write", data.args)
    actor, name, args = data.actor, "test_write", data.args
    if change == "expired":
        audit.now = preview.expires_at
    elif change == "tool":
        name = "test_other"
    elif change == "parameters":
        args = args | {"value": "modifiée"}
    elif change == "conversation":
        actor = Actor(uuid4(), principal=actor.principal)
    elif change == "actor":
        principal = Principal(uuid4(), CANDIDATE, None)
        actor = Actor(actor.conversation_id, principal=principal)
        data.lookup.return_value = Resource(data.resource.id, owner_id=principal.user_id)
    else:
        data.lookup.return_value = Resource(uuid4(), owner_id=actor.principal.user_id)
    error = ConfirmationExpired if change == "expired" else ConfirmationInvalid
    with pytest.raises(error):
        registry.TurnTools(data.db, actor).execute(
            name, args, approval=ExplicitApproval(preview.id, True)
        )
    data.handler.assert_not_called()


@pytest.mark.parametrize(
    ("failure", "status"),
    [
        (ToolPermissionDenied, 403),
        (ToolRateLimited, 429),
        (ConfirmationRequired, 409),
        (ConfirmationExpired, 410),
        (ConfirmationInvalid, 409),
        (ConfirmationReused, 409),
    ],
)
def test_json_and_sse_agree_on_security_failure(monkeypatch, failure, status):
    calls = Mock(side_effect=failure)
    monkeypatch.setattr(registry.TurnTools, "_prepare", calls)
    monkeypatch.setattr(chat, "_failed", Mock())
    api = client(monkeypatch, Mock(), owner=SimpleNamespace(id=uuid4()))
    conversation = uuid4()
    response = api.post("/chat", json={"conversation_id": str(conversation), "message": QUESTION})
    stream = api.post(f"/sessions/{conversation}/messages", json={"message": QUESTION})
    error = streamed(stream)["error"]
    assert response.status_code == error["status"] == status
    assert response.json()["detail"] == error["message"]
    if failure is ToolRateLimited:
        assert int(response.headers["Retry-After"]) == error["retry_after"] == 60
