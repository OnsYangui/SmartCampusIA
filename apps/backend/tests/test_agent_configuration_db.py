"""Persistence checks for the disposable PostgreSQL database managed by the CI suite."""

from dataclasses import replace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy import Connection, select
from sqlalchemy.orm import Session

from app.agents.configuration import read_configuration, update_configuration
from app.agents.policy import Actor
from app.agents.registry import ADMISSION_TOOL, TOOLS, ToolUnavailable, TurnTools
from app.models import AuditLog
from app.schemas.agent_config import AgentPatch
from tests.factories import insert


def test_configuration_is_visible_in_a_new_session_and_audited(conn: Connection, monkeypatch):
    admin_id = insert(conn, "users", email="sa67@example.test", password_hash="x", role="admin")
    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
        initial = read_configuration(session)
        assert initial.revision == 0
        update_configuration(
            session,
            AgentPatch(revision=initial.revision, sources={"admission": False}),
            admin_id,
            tool_ids=frozenset(TOOLS),
        )
    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
        current = read_configuration(session)
        assert current.revision == 1 and current.tool_enabled(ADMISSION_TOOL)
        assert not current.source_enabled("admission")
        assert current.changes["source:admission"].updated_by == admin_id
        audit = session.scalars(
            select(AuditLog).where(AuditLog.action == "agent_configuration_changed")
        ).one()
        assert audit.actor_user_id == admin_id and audit.details["revision"] == current.revision

        handler = Mock(return_value="conditions publiées")
        monkeypatch.setitem(TOOLS, ADMISSION_TOOL, replace(TOOLS[ADMISSION_TOOL], handler=handler))
        visitor = uuid4()
        actor = Actor(uuid4(), visitor, visitor)
        args = {"program_query": "IIT-LIC-INFO"}
        with pytest.raises(ToolUnavailable):
            TurnTools(session, actor).execute(ADMISSION_TOOL, args)
        handler.assert_not_called()
        update_configuration(
            session,
            AgentPatch(revision=current.revision, sources={"admission": True}),
            admin_id,
            tool_ids=frozenset(TOOLS),
        )
        assert TurnTools(session, actor).execute(ADMISSION_TOOL, args) == "conditions publiées"
        assert (
            session.scalars(select(AuditLog).where(AuditLog.action == "agent_tool_call"))
            .one()
            .entity_id
            == actor.conversation_id
        )
