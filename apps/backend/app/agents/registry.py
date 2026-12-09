from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.agents.action_log import ActionLog, ConfirmationPreview, ExplicitApproval, arguments_digest
from app.agents.policy import (
    VISITOR,
    Actor,
    Resource,
    ToolPermissionDenied,
    ToolRateLimited,
    authorize_actor,
    authorize_resource,
)
from app.agents.tools.admission import (
    AdmissionArguments,
    AdmissionResult,
    get_admission_requirements,
)

ADMISSION_TOOL = "get_admission_requirements"


class UnknownTool(ValueError):
    pass


class ToolUnavailable(Exception):
    pass


class ToolExecutionError(Exception):
    pass


@dataclass(frozen=True)
class Tool:
    arguments: type[BaseModel]
    handler: Callable
    roles: frozenset[str]
    resource: Callable[[Session, BaseModel], Resource | None] | None = None
    write_label: str | None = None


TOOLS = {ADMISSION_TOOL: Tool(AdmissionArguments, get_admission_requirements, frozenset({VISITOR}))}
ALLOWED_TOOLS = frozenset({ADMISSION_TOOL})


class TurnTools:
    """Authorize and reserve at most one registered action per answer."""

    def __init__(self, session: Session, actor: Actor | None = None):
        self.session = session
        self.actor = actor
        self.called = False

    def _prepare(
        self, name: str, arguments: dict
    ) -> tuple[Tool, Actor, BaseModel, Resource | None]:
        tool = TOOLS.get(name)
        if tool is None:
            raise UnknownTool(name)
        if name not in ALLOWED_TOOLS:
            raise ToolUnavailable(name)
        parsed = tool.arguments.model_validate(arguments)
        actor = self.actor
        role = authorize_actor(self.session, actor, tool.roles)
        assert actor is not None  # authorization refuses a missing actor
        resource = tool.resource(self.session, parsed) if tool.resource else None
        if tool.resource is not None or tool.write_label is not None:
            if resource is None:
                raise ToolPermissionDenied
            authorize_resource(actor, role, resource)
        return tool, actor, parsed, resource

    def preview(self, name: str, arguments: dict) -> ConfirmationPreview:
        """Prepares a displayable preview for a trusted API caller, outside chat/model output."""
        tool, actor, parsed, resource = self._prepare(name, arguments)
        if tool.write_label is None or resource is None:
            raise ToolPermissionDenied
        return ActionLog(self.session).issue(actor, name, tool.write_label, resource, parsed)

    def execute(
        self, name: str, arguments: dict, *, approval: ExplicitApproval | None = None
    ) -> AdmissionResult:
        if self.called:
            raise ToolRateLimited(name)
        try:
            tool, actor, parsed, resource = self._prepare(name, arguments)
            self.called = True
            write_resource = None
            if tool.write_label is not None:
                assert resource is not None  # writes require a verified resource
                write_resource = resource
            ActionLog(self.session).reserve(
                actor,
                name,
                arguments_digest(parsed),
                write_resource=write_resource,
                approval=approval,
            )
            return tool.handler(self.session, parsed)
        except SQLAlchemyError as error:
            # The chat routes record the error using the request's database session.
            self.session.rollback()
            raise ToolExecutionError(name) from error
