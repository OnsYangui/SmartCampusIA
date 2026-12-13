from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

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


TOOLS = {ADMISSION_TOOL: Tool(AdmissionArguments, get_admission_requirements)}
ALLOWED_TOOLS = frozenset({ADMISSION_TOOL})


class TurnTools:
    """SA-62 supports one read-only catalogue call per answer."""

    def __init__(self, session: Session):
        self.session = session
        self.called = False

    def execute(self, name: str, arguments: dict[str, str]) -> AdmissionResult:
        tool = TOOLS.get(name)
        if tool is None:
            raise UnknownTool(name)
        if name not in ALLOWED_TOOLS or self.called:
            raise ToolUnavailable(name)
        parsed = tool.arguments.model_validate(arguments)
        self.called = True
        try:
            return tool.handler(self.session, parsed)
        except SQLAlchemyError as error:
            # The chat routes record the error using the request's database session.
            self.session.rollback()
            raise ToolExecutionError(name) from error
