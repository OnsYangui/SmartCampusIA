"""SA-78 — Interview question bank and evaluation criteria of each programme.

The bank feeds the intelligent interview: for a programme, questions with their reference answer
and difficulty, and the criteria (with a weight in percent) the answers are graded on. A criterion
belongs to the whole programme or to one question of it. Reference answers must never reach
candidates, so the whole API is reserved to staff.

Nothing is physically deleted (the backend role has no DELETE privilege): entries are archived.
Like fees, any edit sends an entry back to draft so that only reviewed data is published, and
only published entries are used by the interview. The published criteria of a scope (the
programme, or one question) weigh 100 % at most.
"""

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, IncompleteError
from app.core.security import Principal
from app.models import EvaluationCriterion, InterviewQuestion, Program
from app.services.catalog import paginate
from app.services.catalog_admin import get_program

type Entry = InterviewQuestion | EvaluationCriterion

MAX_WEIGHT = Decimal(100)


def _save[T](session: Session, entity: T) -> T:
    session.add(entity)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise
    session.refresh(entity)
    return entity


def _assign[T](entity: T, values: dict[str, Any]) -> T:
    for name, value in values.items():
        setattr(entity, name, value)
    return entity


def _edited(values: dict[str, Any]) -> dict[str, Any]:
    """Any edit (an archived entry too) goes back to draft: it is reviewed before it is used."""
    return values | {"status": "draft", "is_active": True}


def _publishable(entry: Entry) -> None:
    if entry.status != "draft":
        raise ConflictError("Seul un brouillon peut être publié")


def _archive(session: Session, entry: Entry) -> Entry:
    if entry.status == "archived":
        raise ConflictError("Déjà archivé")
    return _save(session, _assign(entry, {"status": "archived", "is_active": False}))


def _contains(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


# Questions
@dataclass(frozen=True)
class QuestionFilters:
    difficulty: str | None = None
    status: str | None = None
    topic: str | None = None
    q: str | None = None


def _questions_query(program_id: uuid.UUID, filters: QuestionFilters) -> Select[Any]:
    query = select(InterviewQuestion).where(InterviewQuestion.program_id == program_id)
    if filters.difficulty:
        query = query.where(InterviewQuestion.difficulty == filters.difficulty)
    if filters.status:
        query = query.where(InterviewQuestion.status == filters.status)
    if filters.topic:
        query = query.where(InterviewQuestion.topic == filters.topic)
    if filters.q:
        query = query.where(InterviewQuestion.text.ilike(_contains(filters.q), escape="\\"))
    return query.order_by(InterviewQuestion.created_at, InterviewQuestion.id)


def list_questions(
    session: Session, program: Program, filters: QuestionFilters, offset: int, limit: int
) -> tuple[list[InterviewQuestion], int]:
    return paginate(session, _questions_query(program.id, filters), offset, limit)


def get_question(
    session: Session, principal: Principal, question_id: uuid.UUID
) -> InterviewQuestion | None:
    question = session.get(InterviewQuestion, question_id)
    if question and get_program(session, principal, question.program_id):
        return question
    return None


def create_question(
    session: Session, principal: Principal, program: Program, values: dict[str, Any]
) -> InterviewQuestion:
    question = InterviewQuestion(program_id=program.id, created_by=principal.user_id, **values)
    return _save(session, question)


def update_question(
    session: Session, question: InterviewQuestion, values: dict[str, Any]
) -> InterviewQuestion:
    return _save(session, _assign(question, _edited(values)))


def publish_question(session: Session, question: InterviewQuestion) -> InterviewQuestion:
    _publishable(question)
    return _save(session, _assign(question, {"status": "published", "is_active": True}))


def archive_question(session: Session, question: InterviewQuestion) -> InterviewQuestion:
    return _archive(session, question)  # type: ignore[return-value]


def close_question(session: Session, question: InterviewQuestion) -> None:
    """DELETE keeps its meaning: the question is archived, and archiving twice changes nothing."""
    _save(session, _assign(question, {"status": "archived", "is_active": False}))


# Criteria
@dataclass(frozen=True)
class CriterionFilters:
    question_id: uuid.UUID | None = None
    program_wide: bool = False  # only the criteria that belong to the whole programme
    status: str | None = None


def _criteria_query(program_id: uuid.UUID, filters: CriterionFilters) -> Select[Any]:
    query = select(EvaluationCriterion).where(EvaluationCriterion.program_id == program_id)
    if filters.question_id:
        query = query.where(EvaluationCriterion.question_id == filters.question_id)
    if filters.program_wide:
        query = query.where(EvaluationCriterion.question_id.is_(None))
    if filters.status:
        query = query.where(EvaluationCriterion.status == filters.status)
    return query.order_by(EvaluationCriterion.created_at, EvaluationCriterion.id)


def list_criteria(
    session: Session, program: Program, filters: CriterionFilters, offset: int, limit: int
) -> tuple[list[EvaluationCriterion], int]:
    return paginate(session, _criteria_query(program.id, filters), offset, limit)


def get_criterion(
    session: Session, principal: Principal, criterion_id: uuid.UUID
) -> EvaluationCriterion | None:
    criterion = session.get(EvaluationCriterion, criterion_id)
    if criterion and get_program(session, principal, criterion.program_id):
        return criterion
    return None


def _own_question(session: Session, program: Program, question_id: uuid.UUID | None) -> None:
    """A criterion on a question must target a question of the same programme."""
    if question_id is None:
        return
    question = session.get(InterviewQuestion, question_id)
    if question is None or question.program_id != program.id:
        raise IncompleteError("La question doit appartenir à la même formation", ["question_id"])


def create_criterion(
    session: Session, program: Program, values: dict[str, Any]
) -> EvaluationCriterion:
    _own_question(session, program, values.get("question_id"))
    return _save(session, EvaluationCriterion(program_id=program.id, **values))


def update_criterion(
    session: Session, program: Program, criterion: EvaluationCriterion, values: dict[str, Any]
) -> EvaluationCriterion:
    _own_question(session, program, values.get("question_id"))
    return _save(session, _assign(criterion, _edited(values)))


def published_weight(session: Session, criterion: EvaluationCriterion) -> Decimal:
    """Weight already published in the scope of the criterion (its question, or the programme)."""
    total = session.scalar(
        select(func.coalesce(func.sum(EvaluationCriterion.weight), 0)).where(
            EvaluationCriterion.program_id == criterion.program_id,
            EvaluationCriterion.question_id.is_not_distinct_from(criterion.question_id),
            EvaluationCriterion.status == "published",
            EvaluationCriterion.id != criterion.id,
        )
    )
    return Decimal(total or 0)


def publish_criterion(session: Session, criterion: EvaluationCriterion) -> EvaluationCriterion:
    _publishable(criterion)
    if published_weight(session, criterion) + criterion.weight > MAX_WEIGHT:
        raise ConflictError("Le total des pondérations publiées dépasse 100 %")
    return _save(session, _assign(criterion, {"status": "published", "is_active": True}))


def archive_criterion(session: Session, criterion: EvaluationCriterion) -> EvaluationCriterion:
    return _archive(session, criterion)  # type: ignore[return-value]


def close_criterion(session: Session, criterion: EvaluationCriterion) -> None:
    _save(session, _assign(criterion, {"status": "archived", "is_active": False}))
