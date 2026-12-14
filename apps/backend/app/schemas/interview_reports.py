"""SA-80 — Bodies of the interview evaluation report, for the staff only.

The report quotes the candidate's answers and the agent's justifications: it is never returned
to candidates by these routes.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from app.schemas.catalog import Schema

Level = Literal["insuffisant", "moyen", "bon", "excellent", "indetermine"]


class CriterionGradeOut(Schema):
    id: str
    label: str
    weight: float
    note: int  # 0 to 10, given by the agent
    justification: str


class EvaluationOut(Schema):
    position: int  # 1-based, in the order asked
    topic: str | None
    question: str
    answer: str
    reliable: bool
    reason: str  # why the answer could not be graded reliably, empty otherwise
    score: float | None  # 0 to 100, None when the answer is not reliable
    criteria: list[CriterionGradeOut]
    strength: str
    difficulty: str


class CriterionAverageOut(Schema):
    label: str
    average: float  # 0 to 100
    answers: int


class ReportOut(Schema):
    interview_id: uuid.UUID
    overall_score: Decimal | None
    level: Level
    summary: str
    strengths: list[str]
    difficulties: list[str]
    criteria: list[CriterionAverageOut]
    evaluations: list[EvaluationOut]
    unreliable_count: int
    model: str
    generated_at: datetime


class CandidateOut(Schema):
    first_name: str | None
    last_name: str | None
    email: str | None


class ProgramOut(Schema):
    id: uuid.UUID
    code: str
    name: str


class InterviewRow(Schema):
    interview_id: uuid.UUID
    candidate: CandidateOut
    program: ProgramOut
    completed_at: datetime
    # None while the report has not been generated.
    report_level: Level | None
    overall_score: Decimal | None
    unreliable_count: int | None
