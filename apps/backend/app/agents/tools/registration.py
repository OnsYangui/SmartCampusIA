"""SA-76 — Pre-registration (SA-74) and interview booking (SA-75) as tools of the agent.

The agent never writes by itself: `submit_preregistration` and `book_interview` are write tools
(`write_label` in the registry). The chat first shows a summary with a confirmation issued by
`TurnTools.preview`; the candidate's click on « Confirmer » brings the explicit approval and
only then the handler runs. The handlers reuse the services of SA-74 and SA-75, so the same
business rules apply as on the /applications and /appointments routes.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.policy import Resource
from app.core.errors import ConflictError, IncompleteError
from app.core.security import Principal
from app.models import Application, Candidate, User
from app.schemas.applications import Phone, Text100, _past
from app.services import applications, appointments

CONSENT_VERSION = "v1"  # same text version as the consent given in the chat (SA-29)


class PreregistrationArguments(BaseModel):
    """Every required field of the pre-registration (SA-74), complete before the summary."""

    model_config = ConfigDict(extra="forbid")

    candidate_id: UUID
    first_name: Text100
    last_name: Text100
    phone: Phone
    birth_date: Annotated[date, AfterValidator(_past)]
    city: Text100
    bac_section: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)
    ]
    bac_average: Annotated[Decimal, Field(ge=0, le=20, decimal_places=2)]
    bac_year: Annotated[int, Field(ge=1990, le=2100)]
    program_id: UUID


class ApplicationArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    application_id: UUID


class BookingArguments(ApplicationArguments):
    slot_id: UUID


class SlotChoice(BaseModel):
    id: UUID
    starts_at: datetime
    ends_at: datetime
    location: str | None


class SlotsResult(BaseModel):
    slots: tuple[SlotChoice, ...] = ()


class ActionResult(BaseModel):
    """What a confirmed action did: `done`, or `refused` with the business reason."""

    status: Literal["done", "refused"]
    message: str
    application_id: UUID | None = None
    starts_at: datetime | None = None
    location: str | None = None


# Ownership: the resource names its owner, checked against the signed-in account.
def candidate_resource(session: Session, arguments: PreregistrationArguments) -> Resource | None:
    candidate = session.get(Candidate, arguments.candidate_id)
    if candidate is None or candidate.user_id is None:
        return None
    return Resource(candidate.id, owner_id=candidate.user_id)


def application_resource(session: Session, arguments: ApplicationArguments) -> Resource | None:
    owner = session.scalar(
        select(Candidate.user_id)
        .join(Application, Application.candidate_id == Candidate.id)
        .where(Application.id == arguments.application_id)
    )
    return Resource(arguments.application_id, owner_id=owner) if owner else None


def _principal(session: Session, candidate_id: UUID) -> Principal:
    """The account that owns the candidate record (already checked by the registry)."""
    candidate = session.get_one(Candidate, candidate_id)
    user = session.get_one(User, candidate.user_id)
    return Principal(user_id=user.id, role=user.role, institution_id=user.institution_id)


# Handlers
def submit_preregistration(session: Session, arguments: PreregistrationArguments) -> ActionResult:
    """Saves the fields in the candidate's draft (created if needed), then submits it."""
    principal = _principal(session, arguments.candidate_id)
    values = arguments.model_dump(exclude={"candidate_id"})
    draft = session.scalar(
        select(Application).where(
            Application.candidate_id == arguments.candidate_id,
            Application.status == applications.DRAFT,
        )
    )
    try:
        if draft is None:
            draft = applications.create_draft(session, principal, values)
        else:
            applications.update_draft(session, draft, values)
        applications.submit(
            session, principal, draft, consent=True, consent_version=CONSENT_VERSION
        )
    except (ConflictError, IncompleteError) as error:
        session.rollback()
        return ActionResult(status="refused", message=str(error))
    return ActionResult(status="done", message="Préinscription envoyée", application_id=draft.id)


def list_interview_slots(session: Session, arguments: ApplicationArguments) -> SlotsResult:
    application = session.get_one(Application, arguments.application_id)
    try:
        slots = appointments.available_slots(session, application)
    except ConflictError:
        return SlotsResult()
    return SlotsResult(
        slots=tuple(SlotChoice.model_validate(s, from_attributes=True) for s in slots)
    )


def book_interview(session: Session, arguments: BookingArguments) -> ActionResult:
    application = session.get_one(Application, arguments.application_id)
    principal = _principal(session, application.candidate_id)
    slot = appointments.find_slot(session, application, arguments.slot_id)
    if slot is None:
        return ActionResult(status="refused", message="Ce créneau n'existe plus")
    try:
        appointments.reserve(session, principal, application, slot)
    except ConflictError as error:
        session.rollback()
        return ActionResult(status="refused", message=str(error))
    return ActionResult(
        status="done",
        message="Rendez-vous confirmé",
        application_id=application.id,
        starts_at=slot.starts_at,
        location=slot.location,
    )
