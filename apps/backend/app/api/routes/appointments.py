"""SA-75 — Interview slots and appointments (SA-5: /slots, /appointments; BF-07, BF-16).

Interview manager: POST /slots records an available slot (published at once), GET /slots lists
the slots of their institution, free or booked, with the candidate who booked each one.
Candidate: GET /slots/available lists the free slots for one of their applications, POST
/appointments books one: the appointment is confirmed and the slot blocked for the others.
A resource of another institution or of another candidate answers 404 (SA-5).
"""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.security import Principal, require_roles
from app.core.db import SessionDep
from app.models import Application
from app.schemas.appointments import (
    AppointmentIn,
    AppointmentOut,
    AvailableSlot,
    SlotIn,
    SlotOut,
    SlotState,
)
from app.services import appointments as service
from app.services.applications import get_application

router = APIRouter(tags=["appointments"])

InterviewManagerDep = Annotated[Principal, Depends(require_roles("interview_manager"))]
CandidateDep = Annotated[Principal, Depends(require_roles("candidate"))]


def _own_application(
    session: SessionDep, principal: CandidateDep, application_id: uuid.UUID
) -> Application:
    application = get_application(session, principal, application_id)
    if application is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Demande introuvable")
    return application


def _out(session: SessionDep, appointment) -> AppointmentOut:
    return AppointmentOut.model_validate(service.appointment_view(session, appointment))


# Interview manager
@router.post("/slots", status_code=status.HTTP_201_CREATED)
def create_slot(body: SlotIn, session: SessionDep, principal: InterviewManagerDep) -> SlotOut:
    """Records a slot available for interviews; candidates can reserve it at once."""
    slot = service.create_slot(session, principal, body.model_dump())
    return SlotOut.model_validate(service.slot_view(session, slot))


@router.get("/slots")
def list_slots(
    session: SessionDep,
    principal: InterviewManagerDep,
    period: Literal["upcoming", "past", "all"] = "upcoming",
    state: SlotState | None = None,
) -> list[SlotOut]:
    """Slots of the institution, each with its state and the appointment that holds it."""
    filters = service.SlotFilters(period=period, state=state)
    return [SlotOut.model_validate(row) for row in service.list_slots(session, principal, filters)]


# Candidate
@router.get("/slots/available")
def list_available_slots(
    session: SessionDep,
    principal: CandidateDep,
    application_id: Annotated[uuid.UUID, Query()],
) -> list[AvailableSlot]:
    """Free future slots of the institution of the application's programme."""
    application = _own_application(session, principal, application_id)
    return [
        AvailableSlot.model_validate(slot) for slot in service.available_slots(session, application)
    ]


@router.post("/appointments", status_code=status.HTTP_201_CREATED)
def reserve_slot(
    body: AppointmentIn, session: SessionDep, principal: CandidateDep
) -> AppointmentOut:
    """Books a free slot: the appointment is confirmed and the slot blocked for the others."""
    application = _own_application(session, principal, body.application_id)
    slot = service.find_slot(session, application, body.slot_id)
    if slot is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Créneau introuvable")
    return _out(session, service.reserve(session, principal, application, slot))
