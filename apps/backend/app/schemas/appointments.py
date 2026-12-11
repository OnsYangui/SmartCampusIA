"""SA-75 — Request and response bodies of the interview slots and appointments."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, StringConstraints, model_validator

from app.schemas.applications import ProgramChoice
from app.schemas.catalog import Schema

Location = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
SlotState = Literal["free", "booked"]


class SlotIn(BaseModel):
    """A slot the interview manager makes available (published at once, RM-06)."""

    starts_at: AwareDatetime  # with its time zone, e.g. 2026-12-15T09:00:00+01:00
    ends_at: AwareDatetime
    location: Location | None = None

    @model_validator(mode="after")
    def _ends_after_start(self) -> "SlotIn":
        if self.ends_at <= self.starts_at:
            raise ValueError("La fin du créneau doit être après son début")
        return self


class Reservation(BaseModel):
    """The appointment that holds a slot, as the interview manager sees it."""

    id: uuid.UUID
    status: str  # accepted (confirmed), done
    application_id: uuid.UUID
    first_name: str | None
    last_name: str | None
    program: ProgramChoice | None
    reserved_at: datetime


class SlotOut(BaseModel):
    id: uuid.UUID
    starts_at: datetime
    ends_at: datetime
    location: str | None
    state: SlotState  # free, or booked by a candidate
    appointment: Reservation | None


class AvailableSlot(Schema):
    """A free slot as the candidate sees it: nothing about the other candidates."""

    id: uuid.UUID
    starts_at: datetime
    ends_at: datetime
    location: str | None


class AppointmentIn(BaseModel):
    application_id: uuid.UUID
    slot_id: uuid.UUID


class AppointmentOut(BaseModel):
    id: uuid.UUID
    status: str  # accepted: the appointment is confirmed
    application_id: uuid.UUID
    application_status: str  # ENTRETIEN_PLANIFIE
    slot: AvailableSlot
    created_at: datetime
    updated_at: datetime
