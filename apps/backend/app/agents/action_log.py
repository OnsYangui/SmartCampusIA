import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.agents.policy import (
    Actor,
    ConfirmationExpired,
    ConfirmationInvalid,
    ConfirmationRequired,
    ConfirmationReused,
    Resource,
    ToolRateLimited,
)
from app.models import AuditLog

WINDOW = timedelta(seconds=60)
PER_CONVERSATION = 6
PER_ARGUMENTS = 3
CONFIRMATION_TTL = timedelta(minutes=5)
_TOOL_CALL = "agent_tool_call"
_ISSUED = "agent_confirmation_issued"
_CONSUMED = "agent_confirmation_consumed"


def arguments_digest(arguments: BaseModel) -> str:
    payload = json.dumps(arguments.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()


@dataclass(frozen=True)
class ConfirmationPreview:
    id: UUID
    action: str
    resource_id: UUID
    parameters: dict[str, object]
    expires_at: datetime


@dataclass(frozen=True)
class ExplicitApproval:
    """Input to a future authenticated, CSRF-protected confirmation endpoint."""

    id: UUID
    accepted: bool


class ActionLog:
    """Shared quota and replay state in the existing append-only PostgreSQL audit log."""

    def __init__(self, session: Session):
        self.bind = session.get_bind()

    def reserve(
        self,
        actor: Actor,
        tool: str,
        digest: str,
        *,
        write_resource: Resource | None = None,
        approval: ExplicitApproval | None = None,
    ) -> None:
        # Commit quota and token consumption together, before invoking even a failing handler.
        lock = int.from_bytes(
            hashlib.sha256(b"agent-quota:" + actor.conversation_id.bytes).digest()[:8],
            "big",
            signed=True,
        )
        with Session(self.bind) as db, db.begin():
            db.execute(select(func.pg_advisory_xact_lock(lock)))
            now = db.scalar(select(func.clock_timestamp()))
            recent = db.scalars(
                select(AuditLog.details)
                .where(
                    AuditLog.entity_type == "conversation",
                    AuditLog.entity_id == actor.conversation_id,
                    AuditLog.action == _TOOL_CALL,
                    AuditLog.created_at > now - WINDOW,
                )
                .limit(PER_CONVERSATION)
            ).all()
            key = {"tool": tool, "digest": digest}
            if len(recent) >= PER_CONVERSATION or recent.count(key) >= PER_ARGUMENTS:
                raise ToolRateLimited
            if write_resource is not None:
                self._consume(db, actor, tool, write_resource, digest, approval, now)
            db.add(
                AuditLog(
                    entity_type="conversation",
                    entity_id=actor.conversation_id,
                    action=_TOOL_CALL,
                    actor_type="agent",
                    agent_name="SmartCampus",
                    created_at=now,
                    details=key,
                )
            )

    def issue(
        self, actor: Actor, tool: str, label: str, resource: Resource, arguments: BaseModel
    ) -> ConfirmationPreview:
        with Session(self.bind) as db, db.begin():
            now = db.scalar(select(func.clock_timestamp()))
            identifier = uuid4()
            db.add(
                AuditLog(
                    id=identifier,
                    entity_type="agent_confirmation",
                    entity_id=resource.id,
                    action=_ISSUED,
                    actor_type="human",
                    actor_user_id=actor.principal.user_id,
                    created_at=now,
                    details={
                        "tool": tool,
                        "digest": arguments_digest(arguments),
                        "conversation": str(actor.conversation_id),
                    },
                )
            )
        return ConfirmationPreview(
            identifier,
            label,
            resource.id,
            arguments.model_dump(mode="json"),
            now + CONFIRMATION_TTL,
        )

    def _consume(
        self,
        db: Session,
        actor: Actor,
        tool: str,
        resource: Resource,
        digest: str,
        approval: ExplicitApproval | None,
        now: datetime,
    ) -> None:
        if approval is None or approval.accepted is not True:
            raise ConfirmationRequired
        issued = db.get(AuditLog, approval.id)
        if (
            issued is None
            or issued.entity_type != "agent_confirmation"
            or issued.action != _ISSUED
            or issued.entity_id != resource.id
            or issued.actor_user_id != actor.principal.user_id
            or issued.details
            != {"tool": tool, "digest": digest, "conversation": str(actor.conversation_id)}
        ):
            raise ConfirmationInvalid
        if now.astimezone(UTC) >= issued.created_at + CONFIRMATION_TTL:
            raise ConfirmationExpired
        used = db.scalar(
            insert(AuditLog)
            .values(
                id=uuid5(NAMESPACE_URL, f"smartcampus-confirmation:{approval.id}"),
                entity_type="agent_confirmation",
                entity_id=resource.id,
                action=_CONSUMED,
                actor_type="human",
                actor_user_id=actor.principal.user_id,
                details={"confirmation": str(approval.id)},
            )
            .on_conflict_do_nothing(index_elements=[AuditLog.id])
            .returning(AuditLog.id)
        )
        if used is None:
            raise ConfirmationReused
