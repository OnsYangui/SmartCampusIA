"""SA-79 — Request and response bodies of the candidate's interactive interview.

Nothing here carries a reference answer or a grading criterion: those stay with the staff.
"""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

from app.schemas.catalog import Schema

InterviewStatus = Literal["in_progress", "completed", "abandoned"]
Difficulty = Literal["easy", "medium", "hard"]

MAX_ANSWER_LENGTH = 4000


class InterviewStart(BaseModel):
    application_id: uuid.UUID


class AnswerIn(BaseModel):
    answer: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_ANSWER_LENGTH)
    ]
    # The question the candidate saw: refused when it is no longer the current one, which makes
    # a double click or a retry after a lost response harmless.
    question_id: uuid.UUID


class QuestionOut(Schema):
    id: uuid.UUID
    position: int  # 1-based, for display
    text: str
    topic: str | None
    difficulty: Difficulty


class ProgressOut(Schema):
    answered: int
    total: int


class InterviewOut(Schema):
    id: uuid.UUID
    application_id: uuid.UUID
    status: InterviewStatus
    progress: ProgressOut
    # None once the interview is completed or abandoned.
    question: QuestionOut | None
    started_at: datetime
    completed_at: datetime | None
