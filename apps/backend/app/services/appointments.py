"""SA-90 — The candidate's interview appointment: free slots, booking, confirmation.

Only the slots published (RM-06) by the interview manager of the candidate's institution are
offered, and only once the orientation is validated (RM-04). A booking is confirmed at once. The
unique index "one accepted appointment per slot" keeps two candidates from taking the same slot:
the one who comes second gets a conflict. Booking moves the application to ENTRETIEN_PLANIFIE,
traced in state_transitions (RM-10).
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, exists, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.core.security import Principal
from app.models import (
    Application,
    Appointment,
    Candidate,
    InterviewSlot,
    Program,
    StateTransition,
    User,
)

DRAFT = "BROUILLON"
READY = "ORIENTATION_VALIDEE"
PLANNED = "ENTRETIEN_PLANIFIE"
TAKEN = ("accepted", "done")  # an appointment that holds its slot
UNAVAILABLE = "Ce créneau n'est plus disponible"
NOT_READY = "Les rendez-vous s'ouvrent une fois votre orientation validée"


def _application(session: Session, principal: Principal) -> Application | None:
    """The candidate's latest submitted application."""
    return session.scalar(
        select(Application)
        .join(Candidate, Candidate.id == Application.candidate_id)
        .where(Candidate.user_id == principal.user_id, Application.status != DRAFT)
        .order_by(Application.created_at.desc())
        .limit(1)
    )


def _booked(session: Session, application: Application) -> tuple[Appointment, InterviewSlot] | None:
    row = session.execute(
        select(Appointment, InterviewSlot)
        .join(InterviewSlot, InterviewSlot.id == Appointment.slot_id)
        .where(Appointment.application_id == application.id, Appointment.status.in_(TAKEN))
        .order_by(Appointment.created_at.desc())
        .limit(1)
    ).first()
    return None if row is None else (row[0], row[1])


def _free_slots(application: Application, now: datetime) -> Select[tuple[InterviewSlot]]:
    """Published, still to come, from the candidate's institution and not taken."""
    institution = (
        select(Program.institution_id).where(Program.id == application.program_id).scalar_subquery()
    )
    return (
        select(InterviewSlot)
        .join(User, User.id == InterviewSlot.published_by)
        .where(
            InterviewSlot.is_published.is_(True),
            InterviewSlot.starts_at > now,
            User.institution_id == institution,
            ~exists(
                select(Appointment.id).where(
                    Appointment.slot_id == InterviewSlot.id, Appointment.status.in_(TAKEN)
                )
            ),
        )
        .order_by(InterviewSlot.starts_at)
    )


def _view(appointment: Appointment, slot: InterviewSlot) -> dict[str, Any]:
    return {
        "id": appointment.id,
        "status": appointment.status,
        "slot": slot,
        "created_at": appointment.created_at,
    }


def overview(session: Session, principal: Principal, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    application = _application(session, principal)
    if application is None:
        return {"state": "no_application", "appointment": None, "slots": []}
    booked = _booked(session, application)
    if booked is not None:
        return {"state": "booked", "appointment": _view(*booked), "slots": []}
    if application.status != READY:
        return {"state": "not_ready", "appointment": None, "slots": []}
    slots = list(session.scalars(_free_slots(application, now)))
    return {"state": "open", "appointment": None, "slots": slots}


def book(
    session: Session, principal: Principal, slot_id: uuid.UUID, now: datetime | None = None
) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    application = _application(session, principal)
    if application is None:
        raise ConflictError(NOT_READY)
    if _booked(session, application) is not None:
        raise ConflictError("Vous avez déjà un rendez-vous")
    if application.status != READY:
        raise ConflictError(NOT_READY)

    # A slot that is unknown, unpublished, past, from another institution or taken is the same
    # answer: it is not available (nothing is revealed about slots the candidate may not see).
    slot = session.scalar(_free_slots(application, now).where(InterviewSlot.id == slot_id))
    if slot is None:
        raise ConflictError(UNAVAILABLE)

    appointment = Appointment(slot_id=slot.id, application_id=application.id, status="accepted")
    session.add(appointment)
    application.status = PLANNED
    session.add(
        StateTransition(
            candidate_id=application.candidate_id,
            application_id=application.id,
            from_state=READY,
            to_state=PLANNED,
            actor_type="human",
            actor_user_id=principal.user_id,
        )
    )
    try:
        session.flush()  # the unique index decides when two candidates book the same slot
    except IntegrityError:
        session.rollback()
        raise ConflictError(UNAVAILABLE) from None
    session.commit()
    return _view(appointment, slot)