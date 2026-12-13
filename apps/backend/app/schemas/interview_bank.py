"""SA-78 — Request and response bodies of the interview question bank and its criteria."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.schemas.catalog import Schema

Difficulty = Literal["easy", "medium", "hard"]
PublicationStatus = Literal["draft", "published", "archived"]


class QuestionIn(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=1000)]
    reference_answer: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)
    ]
    difficulty: Difficulty = "medium"
    topic: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
        | None
    ) = None


class QuestionManaged(Schema):
    id: uuid.UUID
    program_id: uuid.UUID
    topic: str | None
    text: str
    reference_answer: str
    difficulty: Difficulty
    status: PublicationStatus
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CriterionIn(BaseModel):
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
    description: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
        | None
    ) = None
    # Weight in percent of the grade of its scope: the whole programme, or one question.
    weight: Annotated[Decimal, Field(gt=0, le=100, max_digits=5, decimal_places=2)]
    question_id: uuid.UUID | None = None


class CriterionManaged(Schema):
    id: uuid.UUID
    program_id: uuid.UUID
    question_id: uuid.UUID | None
    label: str
    description: str | None
    weight: Decimal
    status: PublicationStatus
    is_active: bool
    created_at: datetime
    updated_at: datetime
