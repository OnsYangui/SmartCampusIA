from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel, ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.agents import configuration
from app.agents.action_log import ActionLog, ConfirmationPreview, ExplicitApproval, arguments_digest
from app.agents.orientation_profile import OrientationProfile
from app.agents.policy import (
    VISITOR,
    Actor,
    Resource,
    ToolPermissionDenied,
    ToolRateLimited,
    authorize_actor,
    authorize_resource,
)
from app.agents.tools.admission import get_admission_requirements
from app.agents.tools.consultation import ConsultationArguments, consult_program
from app.agents.tools.fees import FeeArguments, get_program_fees
from app.agents.tools.orientation import OrientationResult, compare_programmes
from app.agents.tools.programs import CatalogueResult, SearchArguments, search_programs
from app.agents.tools.programs import ProgramArguments as AdmissionArguments
from app.agents.tools.registration import (
    ActionResult,
    ApplicationArguments,
    BookingArguments,
    PreregistrationArguments,
    SlotsResult,
    application_resource,
    book_interview,
    candidate_resource,
    list_interview_slots,
    submit_preregistration,
)
from app.core.security import CANDIDATE
from app.schemas.agent_config import AgentState, SourceId

ADMISSION_TOOL = "get_admission_requirements"
PROGRAM_TOOL = "search_programs"
FEES_TOOL = "get_program_fees"
CONSULT_TOOL = "consult_program"
ORIENTATION_TOOL = "compare_orientation_programmes"
PREREGISTRATION_TOOL = "submit_preregistration"
SLOTS_TOOL = "list_interview_slots"
BOOKING_TOOL = "book_interview"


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
    name: str = ""
    description: str = ""
    category: str = "catalogue"
    sources: tuple[SourceId, ...] = ()


_PUBLIC_VISITOR = frozenset({VISITOR})
_SIGNED_IN_CANDIDATE = frozenset({CANDIDATE})
TOOLS = {
    ADMISSION_TOOL: Tool(
        AdmissionArguments,
        get_admission_requirements,
        _PUBLIC_VISITOR,
        name="Conditions d’admission",
        description="Consulte les prérequis publiés d’une formation.",
        sources=("catalogue", "admission"),
    ),
    PROGRAM_TOOL: Tool(
        SearchArguments,
        search_programs,
        _PUBLIC_VISITOR,
        name="Recherche de formations",
        description="Recherche les formations publiées du catalogue.",
        sources=("catalogue",),
    ),
    FEES_TOOL: Tool(
        FeeArguments,
        get_program_fees,
        _PUBLIC_VISITOR,
        name="Tarifs publiés",
        description="Consulte les tarifs valides d’une formation.",
        sources=("catalogue", "fees"),
    ),
    CONSULT_TOOL: Tool(
        ConsultationArguments,
        consult_program,
        _PUBLIC_VISITOR,
        name="Consultation groupée",
        description="Consulte plusieurs rubriques d’une formation.",
        sources=("catalogue", "admission", "fees"),
    ),
    ORIENTATION_TOOL: Tool(
        OrientationProfile,
        compare_programmes,
        _PUBLIC_VISITOR,
        name="Orientation personnalisée",
        description="Compare le profil aux prérequis publiés.",
        category="orientation",
        sources=("catalogue", "admission"),
    ),
    # SA-76 — the candidate's own procedures: signed-in account, own resource, confirmation.
    PREREGISTRATION_TOOL: Tool(
        PreregistrationArguments,
        submit_preregistration,
        _SIGNED_IN_CANDIDATE,
        candidate_resource,
        "Envoyer la demande de préinscription",
        name="Préinscription",
        description="Envoie la préinscription du candidat après sa confirmation.",
        category="demarches",
    ),
    SLOTS_TOOL: Tool(
        ApplicationArguments,
        list_interview_slots,
        _SIGNED_IN_CANDIDATE,
        application_resource,
        name="Créneaux d’entretien",
        description="Liste les créneaux libres pour la demande du candidat.",
        category="demarches",
    ),
    BOOKING_TOOL: Tool(
        BookingArguments,
        book_interview,
        _SIGNED_IN_CANDIDATE,
        application_resource,
        "Réserver le rendez-vous d’entretien",
        name="Réservation d’entretien",
        description="Réserve le créneau choisi après la confirmation du candidat.",
        category="demarches",
    ),
}
ALLOWED_TOOLS = frozenset(TOOLS)


def tool_available(state: AgentState, name: str, parsed: BaseModel | None = None) -> bool:
    tool = TOOLS[name]
    if name not in ALLOWED_TOOLS or not state.tool_enabled(name):
        return False
    if not any(state.permits(role) for role in tool.roles):
        return False
    if isinstance(parsed, ConsultationArguments) and name == CONSULT_TOOL:
        return state.source_enabled("catalogue") and all(
            state.source_enabled(section) for section in parsed.sections if section != "program"
        )
    if parsed is None and name == CONSULT_TOOL:
        return state.source_enabled("catalogue") and (
            state.source_enabled("admission") or state.source_enabled("fees")
        )
    return all(state.source_enabled(source) for source in tool.sources)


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
        state = configuration.read_configuration(self.session)
        if not state.permits(role) or not tool_available(state, name, parsed):
            raise ToolUnavailable(name)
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
    ) -> CatalogueResult | OrientationResult | SlotsResult | ActionResult:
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
            try:
                return tool.handler(self.session, parsed)
            except ValidationError as error:
                # Invalid catalogue records are provider errors, not invalid user arguments.
                raise ToolExecutionError(name) from error
        except SQLAlchemyError as error:
            # The chat routes record the error using the request's database session.
            self.session.rollback()
            raise ToolExecutionError(name) from error
