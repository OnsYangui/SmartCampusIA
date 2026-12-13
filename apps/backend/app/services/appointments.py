"""SA-75 — Interview slots and appointments (SA-5: /slots, /appointments; BF-07, BF-16).

The interview manager records the slots they make available; they are published at once
(RM-06) and belong to the manager's institution. A candidate whose orientation is validated
(RM-04) sees the free future slots of the institution of their programme and chooses one: the
appointment is confirmed at once, the application moves to ENTRETIEN_PLANIFIE (traced in
state_transitions, RM-10) and the slot is blocked for every other candidate.

Two candidates choosing the same slot at the same instant: the slot row is locked while the
choice is checked, and the uq_appointments_one_accepted_per_slot index (0002) refuses the
second one anyway.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, IncompleteError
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

READY = "ORIENTATION_VALIDEE"  # RM-04: no appointment before the orientation is validated
PLANNED = "ENTRETIEN_PLANIFIE"
# A proposed, confirmed or done appointment holds its slot; declined or cancelled ones free it.
ACTIVE = ("proposed", "accepted", "done")


@dataclass(frozen=True)
class SlotFilters:
    period: str = "upcoming"  # upcoming, past, all
    state: str | None = None  # free, booked


def _now() -> datetime:
    return datetime.now(UTC)


def _institution_slots(principal: Principal) -> Select[tuple[InterviewSlot]]:
    """Slots published by the staff of the principal's institution."""
    return (
        select(InterviewSlot)
        .join(User, User.id == InterviewSlot.published_by)
        .where(User.institution_id == principal.institution_id)
    )


def _active_appointment(session: Session, slot_id: uuid.UUID) -> Appointment | None:
    return session.scalar(
        select(Appointment).where(Appointment.slot_id == slot_id, Appointment.status.in_(ACTIVE))
    )


def _program_institution(session: Session, application: Application) -> uuid.UUID | None:
    if application.program_id is None:
        return None
    return session.scalar(
        select(Program.institution_id).where(Program.id == application.program_id)
    )


# Interview manager
def create_slot(session: Session, principal: Principal, values: dict[str, Any]) -> InterviewSlot:
    if values["starts_at"] <= _now():
        raise IncompleteError("Un créneau doit commencer dans le futur", ["starts_at"])
    overlap = session.scalar(
        select(InterviewSlot.id).where(
            InterviewSlot.published_by == principal.user_id,
            InterviewSlot.starts_at < values["ends_at"],
            InterviewSlot.ends_at > values["starts_at"],
        )
    )
    if overlap:
        raise ConflictError("Ce créneau chevauche un de vos créneaux déjà enregistrés")
    slot = InterviewSlot(published_by=principal.user_id, is_published=True, **values)
    session.add(slot)
    session.commit()
    return slot


def list_slots(session: Session, principal: Principal, filters: SlotFilters) -> list[dict]:
    query = _institution_slots(principal)
    if filters.period == "upcoming":
        query = query.where(InterviewSlot.ends_at >= _now())
    elif filters.period == "past":
        query = query.where(InterviewSlot.ends_at < _now())
    order = InterviewSlot.starts_at.desc() if filters.period == "past" else InterviewSlot.starts_at
    rows = [slot_view(session, slot) for slot in session.scalars(query.order_by(order))]
    if filters.state:
        rows = [row for row in rows if row["state"] == filters.state]
    return rows


def slot_view(session: Session, slot: InterviewSlot) -> dict[str, Any]:
    appointment = _active_appointment(session, slot.id)
    reservation = None
    if appointment is not None:
        application = session.get_one(Application, appointment.application_id)
        candidate = session.get_one(Candidate, application.candidate_id)
        program = session.get(Program, application.program_id) if application.program_id else None
        reservation = {
            "id": appointment.id,
            "status": appointment.status,
            "application_id": application.id,
            "first_name": candidate.first_name,
            "last_name": candidate.last_name,
            "program": program,
            "reserved_at": appointment.created_at,
        }
    return {
        "id": slot.id,
        "starts_at": slot.starts_at,
        "ends_at": slot.ends_at,
        "location": slot.location,
        "state": "booked" if appointment else "free",
        "appointment": reservation,
    }


# Candidate
def available_slots(session: Session, application: Application) -> list[InterviewSlot]:
    """Published, future and free slots of the institution of the application's programme."""
    if application.status != READY:
        raise ConflictError("Les rendez-vous s'ouvrent une fois votre orientation validée")
    institution = _program_institution(session, application)
    taken = select(Appointment.slot_id).where(Appointment.status.in_(ACTIVE))
    return list(
        session.scalars(
            select(InterviewSlot)
            .join(User, User.id == InterviewSlot.published_by)
            .where(
                User.institution_id == institution,
                InterviewSlot.is_published.is_(True),
                InterviewSlot.starts_at > _now(),
                InterviewSlot.id.not_in(taken),
            )
            .order_by(InterviewSlot.starts_at)
        )
    )


def find_slot(
    session: Session, application: Application, slot_id: uuid.UUID
) -> InterviewSlot | None:
    """A published slot of the application's institution, locked until the reservation ends.

    A second reservation of the same slot waits for the first one, then sees it. Unknown,
    unpublished (RM-06) or other institutions' slots are missing (404).
    """
    return session.scalar(
        select(InterviewSlot)
        .join(User, User.id == InterviewSlot.published_by)
        .where(
            InterviewSlot.id == slot_id,
            InterviewSlot.is_published.is_(True),
            User.institution_id == _program_institution(session, application),
        )
        .with_for_update(of=InterviewSlot)
    )


def reserve(
    session: Session, principal: Principal, application: Application, slot: InterviewSlot
) -> Appointment:
    """Books a free slot for the application: confirmed at once, the slot is then blocked."""
    if application.status != READY:
        raise ConflictError("Les rendez-vous s'ouvrent une fois votre orientation validée")
    if slot.starts_at <= _now():
        raise ConflictError("Ce créneau est déjà passé")
    if _active_appointment(session, slot.id) is not None:
        raise ConflictError("Ce créneau est déjà réservé : choisissez-en un autre")
    if session.scalar(
        select(Appointment.id).where(
            Appointment.application_id == application.id, Appointment.status.in_(ACTIVE)
        )
    ):
        raise ConflictError("Vous avez déjà un rendez-vous pour cette demande")

    appointment = Appointment(slot_id=slot.id, application_id=application.id, status="accepted")
    application.status = PLANNED
    session.add_all(
        [
            appointment,
            StateTransition(
                candidate_id=application.candidate_id,
                application_id=application.id,
                from_state=READY,
                to_state=PLANNED,
                actor_type="human",
                actor_user_id=principal.user_id,
                reason="Rendez-vous d'entretien choisi par le candidat",
            ),
        ]
    )
    try:
        session.commit()
    except IntegrityError:  # booked by someone else in the meantime
        session.rollback()
        raise ConflictError("Ce créneau est déjà réservé : choisissez-en un autre") from None
    return appointment


def appointment_view(session: Session, appointment: Appointment) -> dict[str, Any]:
    slot = session.get_one(InterviewSlot, appointment.slot_id)
    application = session.get_one(Application, appointment.application_id)
    return {
        "id": appointment.id,
        "status": appointment.status,
        "application_id": application.id,
        "application_status": application.status,
        "slot": slot,
        "created_at": appointment.created_at,
        "updated_at": appointment.updated_at,
    }
