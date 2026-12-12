"""SA-90 — Interview appointment of the candidate (SA-5: /appointments, BF-07).

GET /appointments/overview tells where the candidate stands and lists the free slots,
POST /appointments books one. A slot that is no longer free, or a dossier that cannot book yet,
answers 409. Reserved to candidate accounts.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.security import Principal, require_roles
from app.core.db import SessionDep
from app.schemas.appointments import AppointmentOut, BookIn, OverviewOut
from app.services import appointments as service

router = APIRouter(prefix="/appointments", tags=["appointments"])

CandidateDep = Annotated[Principal, Depends(require_roles("candidate"))]


@router.get("/overview")
def read_overview(session: SessionDep, principal: CandidateDep) -> OverviewOut:
    """The state of the appointment and, when it can be booked, the free slots."""
    return OverviewOut.model_validate(service.overview(session, principal))


@router.post("", status_code=status.HTTP_201_CREATED)
def book_slot(body: BookIn, session: SessionDep, principal: CandidateDep) -> AppointmentOut:
    """Books a slot; the appointment is confirmed at once."""
    return AppointmentOut.model_validate(service.book(session, principal, body.slot_id))