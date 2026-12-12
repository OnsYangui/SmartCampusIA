"""SA-90 — The candidate's view of the interview slots and of the appointment."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class SlotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    starts_at: datetime
    ends_at: datetime
    location: str | None


class AppointmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    slot: SlotOut
    created_at: datetime


class OverviewOut(BaseModel):
    """Where the candidate stands: nothing to book yet, free slots to choose from, or booked."""

    state: Literal["no_application", "not_ready", "open", "booked"]
    appointment: AppointmentOut | None = None
    slots: list[SlotOut] = []


class BookIn(BaseModel):
    slot_id: uuid.UUID