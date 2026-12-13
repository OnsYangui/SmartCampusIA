"""SA-79 — Interactive interview of the candidate (SA-5: /interviews).

Reserved to candidate accounts. Another candidate's application or interview answers 404 so that
its existence is not revealed. No reference answer or criterion is ever returned.

Starting an interview asks the agent to choose the questions (SA-61): when the local model is
unreachable or its answer is unusable, the start answers 503 instead of falling back silently.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.api.security import Principal, SettingsDep, require_roles
from app.core.db import SessionDep
from app.models import InterviewSession
from app.schemas.interview import AnswerIn, InterviewOut, InterviewStart
from app.services import interview as service
from app.services.applications import get_application
from app.services.chat import LLMResponseError, LLMTimeoutError, LLMUnavailableError
from app.services.llm_gate import Busy

router = APIRouter(prefix="/interviews", tags=["interviews"])

CandidateDep = Annotated[Principal, Depends(require_roles("candidate"))]


def _out(session: SessionDep, interview: InterviewSession) -> InterviewOut:
    return InterviewOut.model_validate(service.view(session, interview))


def _missing() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Entretien introuvable")


@router.post("", status_code=status.HTTP_201_CREATED)
async def start_interview(
    body: InterviewStart,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    principal: CandidateDep,
) -> InterviewOut:
    """Starts the interview (the agent chooses the questions), or resumes the open one (200)."""
    application = get_application(session, principal, body.application_id)
    if application is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Demande introuvable")
    try:
        interview, created = await service.start_interview(
            session, settings, principal, application
        )
    except (LLMUnavailableError, LLMTimeoutError, Busy):
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Le service d'entretien (agent IA) ne répond pas : réessayez dans un instant",
        ) from None
    except LLMResponseError:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "L'agent d'entretien a renvoyé une réponse inutilisable : réessayez dans un instant",
        ) from None
    if not created:
        response.status_code = status.HTTP_200_OK
    return _out(session, interview)


@router.get("/current")
def read_current_interview(
    application_id: uuid.UUID, session: SessionDep, principal: CandidateDep
) -> InterviewOut:
    """The open interview of an application, to resume it, or else its completed one."""
    interview = service.latest_interview(session, principal, application_id)
    if interview is None:
        raise _missing()
    return _out(session, interview)


@router.get("/{interview_id}")
def read_interview(
    interview_id: uuid.UUID, session: SessionDep, principal: CandidateDep
) -> InterviewOut:
    interview = service.get_interview(session, principal, interview_id)
    if interview is None:
        raise _missing()
    return _out(session, interview)


@router.post("/{interview_id}/answers")
def answer_question(
    interview_id: uuid.UUID, body: AnswerIn, session: SessionDep, principal: CandidateDep
) -> InterviewOut:
    """Stores the answer and returns the next question, or the completed interview."""
    interview = service.submit_answer(
        session, principal, interview_id, body.question_id, body.answer
    )
    if interview is None:
        raise _missing()
    return _out(session, interview)


@router.post("/{interview_id}/abandon")
def abandon_interview(
    interview_id: uuid.UUID, session: SessionDep, principal: CandidateDep
) -> InterviewOut:
    interview = service.abandon_interview(session, principal, interview_id)
    if interview is None:
        raise _missing()
    return _out(session, interview)
