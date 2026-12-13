"""SA-78 — Interview question bank and evaluation criteria, per programme.

Reference answers must never reach candidates: every route is reserved to staff. Academic
managers and administrators manage the bank; interview managers may read it. Out-of-scope
resources answer 404, so their existence is not revealed (SA-5).
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import StringConstraints

from app.api.pagination import Page, PageDep
from app.api.security import CatalogManagerDep, Principal, require_roles
from app.core.db import SessionDep
from app.models import EvaluationCriterion, InterviewQuestion, Program
from app.schemas.interview_bank import (
    CriterionIn,
    CriterionManaged,
    Difficulty,
    PublicationStatus,
    QuestionIn,
    QuestionManaged,
)
from app.services import catalog_admin
from app.services import interview_bank as bank
from app.services.interview_bank import CriterionFilters, QuestionFilters

router = APIRouter(prefix="/manage", tags=["interview question bank"])

BankReaderDep = Annotated[
    Principal, Depends(require_roles("admin", "academic_manager", "interview_manager"))
]
SearchTerm = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]


def _found[T](resource: T | None, message: str) -> T:
    if resource is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, message)
    return resource


def _program_of(session: SessionDep, principal: Principal, program_id: uuid.UUID) -> Program:
    return _found(
        catalog_admin.get_program(session, principal, program_id), "Formation introuvable"
    )


def _readable_program(
    session: SessionDep, principal: BankReaderDep, program_id: uuid.UUID
) -> Program:
    return _program_of(session, principal, program_id)


def _writable_program(
    session: SessionDep, principal: CatalogManagerDep, program_id: uuid.UUID
) -> Program:
    return _program_of(session, principal, program_id)


ReadableProgram = Annotated[Program, Depends(_readable_program)]
WritableProgram = Annotated[Program, Depends(_writable_program)]


def _readable_question(
    session: SessionDep, principal: BankReaderDep, question_id: uuid.UUID
) -> InterviewQuestion:
    return _found(bank.get_question(session, principal, question_id), "Question introuvable")


def _writable_question(
    session: SessionDep, principal: CatalogManagerDep, question_id: uuid.UUID
) -> InterviewQuestion:
    return _found(bank.get_question(session, principal, question_id), "Question introuvable")


ReadableQuestion = Annotated[InterviewQuestion, Depends(_readable_question)]
WritableQuestion = Annotated[InterviewQuestion, Depends(_writable_question)]


def _readable_criterion(
    session: SessionDep, principal: BankReaderDep, criterion_id: uuid.UUID
) -> EvaluationCriterion:
    return _found(bank.get_criterion(session, principal, criterion_id), "Critère introuvable")


def _writable_criterion(
    session: SessionDep, principal: CatalogManagerDep, criterion_id: uuid.UUID
) -> EvaluationCriterion:
    return _found(bank.get_criterion(session, principal, criterion_id), "Critère introuvable")


ReadableCriterion = Annotated[EvaluationCriterion, Depends(_readable_criterion)]
WritableCriterion = Annotated[EvaluationCriterion, Depends(_writable_criterion)]


# Questions
@router.get("/programs/{program_id}/questions")
def list_questions(
    session: SessionDep,
    program: ReadableProgram,
    page: PageDep,
    difficulty: Annotated[Difficulty | None, Query()] = None,
    status_: Annotated[PublicationStatus | None, Query(alias="status")] = None,
    topic: Annotated[SearchTerm | None, Query()] = None,
    q: Annotated[SearchTerm | None, Query()] = None,
) -> Page[QuestionManaged]:
    """The questions of a programme, drafts and archived ones included."""
    filters = QuestionFilters(difficulty=difficulty, status=status_, topic=topic, q=q)
    items, total = bank.list_questions(session, program, filters, page.offset, page.size)
    return Page.of(QuestionManaged, items, total, page)


@router.post("/programs/{program_id}/questions", status_code=status.HTTP_201_CREATED)
def create_question(
    session: SessionDep, principal: CatalogManagerDep, program: WritableProgram, body: QuestionIn
) -> QuestionManaged:
    return QuestionManaged.model_validate(
        bank.create_question(session, principal, program, body.model_dump())
    )


@router.get("/questions/{question_id}")
def get_question(question: ReadableQuestion) -> QuestionManaged:
    return QuestionManaged.model_validate(question)


@router.put("/questions/{question_id}")
def update_question(
    session: SessionDep, question: WritableQuestion, body: QuestionIn
) -> QuestionManaged:
    """Saves the question as a draft: it is published again after review."""
    return QuestionManaged.model_validate(
        bank.update_question(session, question, body.model_dump())
    )


@router.delete("/questions/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
def close_question(session: SessionDep, question: WritableQuestion) -> Response:
    """Archives the question; it is never physically deleted."""
    bank.close_question(session, question)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/questions/{question_id}/publish")
def publish_question(session: SessionDep, question: WritableQuestion) -> QuestionManaged:
    return QuestionManaged.model_validate(bank.publish_question(session, question))


@router.post("/questions/{question_id}/archive")
def archive_question(session: SessionDep, question: WritableQuestion) -> QuestionManaged:
    return QuestionManaged.model_validate(bank.archive_question(session, question))


# Criteria
@router.get("/programs/{program_id}/criteria")
def list_criteria(
    session: SessionDep,
    program: ReadableProgram,
    page: PageDep,
    question_id: Annotated[uuid.UUID | None, Query()] = None,
    program_wide: Annotated[bool, Query()] = False,
    status_: Annotated[PublicationStatus | None, Query(alias="status")] = None,
) -> Page[CriterionManaged]:
    """The criteria of a programme: its own, and those of its questions."""
    filters = CriterionFilters(question_id=question_id, program_wide=program_wide, status=status_)
    items, total = bank.list_criteria(session, program, filters, page.offset, page.size)
    return Page.of(CriterionManaged, items, total, page)


@router.post("/programs/{program_id}/criteria", status_code=status.HTTP_201_CREATED)
def create_criterion(
    session: SessionDep, program: WritableProgram, body: CriterionIn
) -> CriterionManaged:
    return CriterionManaged.model_validate(
        bank.create_criterion(session, program, body.model_dump())
    )


@router.get("/criteria/{criterion_id}")
def get_criterion(criterion: ReadableCriterion) -> CriterionManaged:
    return CriterionManaged.model_validate(criterion)


@router.put("/criteria/{criterion_id}")
def update_criterion(
    session: SessionDep,
    principal: CatalogManagerDep,
    criterion: WritableCriterion,
    body: CriterionIn,
) -> CriterionManaged:
    """Saves the criterion as a draft: it is published again after review."""
    program = _program_of(session, principal, criterion.program_id)
    return CriterionManaged.model_validate(
        bank.update_criterion(session, program, criterion, body.model_dump())
    )


@router.delete("/criteria/{criterion_id}", status_code=status.HTTP_204_NO_CONTENT)
def close_criterion(session: SessionDep, criterion: WritableCriterion) -> Response:
    """Archives the criterion; it is never physically deleted."""
    bank.close_criterion(session, criterion)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/criteria/{criterion_id}/publish")
def publish_criterion(session: SessionDep, criterion: WritableCriterion) -> CriterionManaged:
    return CriterionManaged.model_validate(bank.publish_criterion(session, criterion))


@router.post("/criteria/{criterion_id}/archive")
def archive_criterion(session: SessionDep, criterion: WritableCriterion) -> CriterionManaged:
    return CriterionManaged.model_validate(bank.archive_criterion(session, criterion))
