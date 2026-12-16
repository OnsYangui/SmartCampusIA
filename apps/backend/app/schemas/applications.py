"""SA-74 — Request and response bodies of the pre-registration (draft, then submission)."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.catalog import Schema

Text100 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Phone = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^\+?[0-9][0-9 ]{7,19}$", max_length=20)
]


def _past(value: date) -> date:
    if value >= date.today():
        raise ValueError("la date de naissance doit être dans le passé")
    return value


class ApplicationIn(BaseModel):
    """Draft content: every field is optional, only the fields sent are saved."""

    first_name: Text100 | None = None
    last_name: Text100 | None = None
    phone: Phone | None = None
    birth_date: Annotated[date, AfterValidator(_past)] | None = None
    city: Text100 | None = None
    bac_section: Annotated[str, StringConstraints(strip_whitespace=True, max_length=50)] | None = (
        None
    )
    bac_average: Annotated[Decimal, Field(ge=0, le=20, decimal_places=2)] | None = None
    bac_year: Annotated[int, Field(ge=1990, le=2100)] | None = None
    program_id: uuid.UUID | None = None


class SubmitIn(BaseModel):
    """The candidate accepts the processing of their data (RM-03) if not done before."""

    consent: bool = False


class WithdrawIn(BaseModel):
    """E3-A — the explicit confirmation of the withdrawal."""

    model_config = ConfigDict(extra="forbid")

    confirm: Literal[True]


class WithdrawOut(BaseModel):
    id: uuid.UUID
    status: str  # ABANDONNE
    appointments_cancelled: int


class ProgramChoice(Schema):
    id: uuid.UUID
    code: str
    name: str
    institution_id: uuid.UUID


class ApplicationOut(BaseModel):
    id: uuid.UUID
    status: str  # BROUILLON, then the SA-13 states (PREINSCRIT…)
    first_name: str | None
    last_name: str | None
    email: str
    phone: str | None
    birth_date: date | None
    city: str | None
    bac_section: str | None
    bac_average: Decimal | None
    bac_year: int | None
    program: ProgramChoice | None
    campaign_id: uuid.UUID | None
    missing_fields: list[str]
    created_at: datetime
    updated_at: datetime
    submitted_at: datetime | None
