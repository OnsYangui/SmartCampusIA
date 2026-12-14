"""SA-79 — Interactive interview of a candidate, with the agent choosing the questions.

The agent (SA-61) selects the questions of the interview: it is given the published bank of the
application's programme (SA-78) and returns the questions to ask, spread over the topics and
ordered from easy to hard. The choice is made once, when the interview starts, and stored in
order in `question_ids`; later edits of the bank never reshuffle an interview in progress.

The candidate then answers one question after the other; each answer is stored and the position
reached is kept, so a candidate who leaves resumes exactly where they stopped. The backend
validates everything (SA-61: the agent proposes, the backend validates). Reference answers and
criteria are never read here.
"""

import json
import uuid
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ConflictError
from app.core.security import Principal
from app.models import (
    Application,
    Candidate,
    InterviewAnswer,
    InterviewQuestion,
    InterviewSession,
)
from app.services.chat import LLMResponseError, LLMTimeoutError, LLMUnavailableError
from app.services.llm_gate import gate

# The orientation is validated (RM-04); the human interview may already be booked.
ELIGIBLE_STATES = frozenset({"ORIENTATION_VALIDEE", "ENTRETIEN_PLANIFIE"})
DEFAULT_QUESTIONS = 5
MAX_QUESTIONS = 10
QUESTION_TEXT_LIMIT = 240  # characters of a question intitulé shown to the agent
MAX_SELECTION_TOKENS = 256  # bounds latency: a short list of identifiers


def _selection_prompt(count: int) -> str:
    return f"""\
Tu prépares l'entretien d'admission d'une formation. On te donne la liste des questions publiées \
de cette formation, chacune avec son identifiant, son thème, sa difficulté et son intitulé.

Règles :
1. Choisis exactement {count} questions distinctes, en les répartissant sur des thèmes différents \
quand c'est possible.
2. Ordonne-les de la plus facile à la plus difficile.
3. N'utilise que les identifiants fournis : n'invente jamais un identifiant.

Réponds uniquement en JSON : {{"question_ids": ["...", "..."]}}."""


SELECTION_SCHEMA = {
    "type": "object",
    "properties": {"question_ids": {"type": "array", "items": {"type": "string"}}},
    "required": ["question_ids"],
}


def _excerpt(text: str) -> str:
    return " ".join(text.split())[:QUESTION_TEXT_LIMIT]


def build_selection_request(settings: Settings, bank: list[InterviewQuestion], count: int) -> dict:
    """The /api/chat body that asks the agent to choose the questions of the interview."""
    listing = "\n".join(
        f"- id={question.id} | thème={question.topic or '—'} | difficulté={question.difficulty}"
        f" | {_excerpt(question.text)}"
        for question in bank
    )
    return {
        "model": settings.ollama_model,
        "stream": False,
        "think": False,
        "format": SELECTION_SCHEMA,
        "keep_alive": settings.ollama_keep_alive,
        "messages": [
            {"role": "system", "content": _selection_prompt(count)},
            {"role": "user", "content": f"Questions publiées de la formation :\n{listing}"},
        ],
        "options": {
            "temperature": 0,
            "num_predict": MAX_SELECTION_TOKENS,
            "num_ctx": settings.ollama_num_ctx,
        },
    }


async def ask_model(settings: Settings, bank: list[InterviewQuestion], count: int) -> str:
    """The agent's raw JSON answer selecting the questions."""
    timeout = httpx.Timeout(
        settings.ollama_timeout_seconds,
        connect=min(5.0, settings.ollama_timeout_seconds),
    )
    try:
        async with httpx.AsyncClient(base_url=settings.ollama_base_url, timeout=timeout) as client:
            response = await client.post(
                "/api/chat", json=build_selection_request(settings, bank, count)
            )
            response.raise_for_status()
    except httpx.TimeoutException as exc:
        raise LLMTimeoutError from exc
    except httpx.HTTPError as exc:
        raise LLMUnavailableError from exc
    try:
        payload = response.json()
        content = payload["message"]["content"]
    except (ValueError, KeyError, TypeError) as exc:
        raise LLMResponseError from exc
    if not isinstance(content, str) or not content.strip():
        raise LLMResponseError("Ollama returned an empty or invalid message")
    return content.strip()


def parse_selection(content: str, bank: list[InterviewQuestion], count: int) -> list[uuid.UUID]:
    """The identifiers returned by the agent, kept only when they are in the bank, in order."""
    try:
        chosen = json.loads(content)["question_ids"]
    except (ValueError, KeyError, TypeError) as exc:
        raise LLMResponseError("Réponse du modèle illisible") from exc
    if not isinstance(chosen, list):
        raise LLMResponseError("Réponse du modèle illisible")
    known = {str(question.id) for question in bank}
    selected: list[uuid.UUID] = []
    seen: set[str] = set()
    for raw in chosen:
        if not isinstance(raw, str) or raw not in known or raw in seen:
            continue
        seen.add(raw)
        selected.append(uuid.UUID(raw))
    return selected[:count]


async def select_questions(
    settings: Settings, bank: list[InterviewQuestion], count: int
) -> list[uuid.UUID]:
    """The questions the agent chooses, in the order it asked for them."""
    async with gate.slot(settings):  # one generation at a time, shared with the chat
        content = await ask_model(settings, bank, count)
    selected = parse_selection(content, bank, count)
    if not selected:
        raise LLMResponseError("L'agent n'a proposé aucune question de la banque")
    return selected


def _owned(principal: Principal, *, for_update: bool = False) -> Any:
    query = (
        select(InterviewSession)
        .join(Application, Application.id == InterviewSession.application_id)
        .join(Candidate, Candidate.id == Application.candidate_id)
        .where(Candidate.user_id == principal.user_id)
    )
    return query.with_for_update(of=InterviewSession) if for_update else query


def get_interview(
    session: Session, principal: Principal, interview_id: uuid.UUID
) -> InterviewSession | None:
    """Only the candidate's own interview: any other one is reported as missing (404)."""
    return session.scalar(_owned(principal).where(InterviewSession.id == interview_id))


def open_interview(
    session: Session, principal: Principal, application_id: uuid.UUID
) -> InterviewSession | None:
    return session.scalar(
        _owned(principal).where(
            InterviewSession.application_id == application_id,
            InterviewSession.status == "in_progress",
        )
    )


def latest_interview(
    session: Session, principal: Principal, application_id: uuid.UUID
) -> InterviewSession | None:
    """The interview to show the candidate: the open one, or else the completed one.

    An abandoned interview is not shown: the candidate may start a new one.
    """
    return session.scalar(
        _owned(principal)
        .where(
            InterviewSession.application_id == application_id,
            InterviewSession.status.in_(("in_progress", "completed")),
        )
        .order_by(InterviewSession.status == "completed", InterviewSession.started_at.desc())
        .limit(1)
    )


async def start_interview(
    session: Session,
    settings: Settings,
    principal: Principal,
    application: Application,
    count: int = DEFAULT_QUESTIONS,
) -> tuple[InterviewSession, bool]:
    """The open interview of the application, or a new one; the flag tells whether it is new.

    The questions are chosen by the agent (one model call at the start); resuming an interview
    already in progress never calls the model, so a candidate who comes back answers at once.
    """
    if application.status not in ELIGIBLE_STATES or application.program_id is None:
        raise ConflictError("L'entretien n'est pas encore ouvert pour cette candidature")
    if (existing := latest_interview(session, principal, application.id)) is not None:
        if existing.status == "completed":
            # The interview is taken once per application: its answers feed the report (SA-80).
            raise ConflictError("Vous avez déjà terminé l'entretien de cette candidature")
        return existing, False

    bank = list(
        session.scalars(
            select(InterviewQuestion).where(
                InterviewQuestion.program_id == application.program_id,
                InterviewQuestion.status == "published",
                InterviewQuestion.is_active.is_(True),
            )
        )
    )
    if not bank:
        raise ConflictError("Aucune question publiée pour cette formation")
    question_ids = await select_questions(settings, bank, min(count, MAX_QUESTIONS))

    interview = InterviewSession(
        application_id=application.id,
        program_id=application.program_id,
        question_ids=question_ids,
    )
    session.add(interview)
    try:
        session.commit()
    except IntegrityError:
        # Two requests started the interview together: the other one wins.
        session.rollback()
        existing = open_interview(session, principal, application.id)
        if existing is None:
            raise
        return existing, False
    session.refresh(interview)
    return interview, True


def current_question(session: Session, interview: InterviewSession) -> InterviewQuestion | None:
    if interview.status != "in_progress" or interview.current_index >= len(interview.question_ids):
        return None
    return session.get(InterviewQuestion, interview.question_ids[interview.current_index])


def submit_answer(
    session: Session,
    principal: Principal,
    interview_id: uuid.UUID,
    question_id: uuid.UUID,
    answer: str,
) -> InterviewSession | None:
    """Stores the answer to the current question and moves to the next one.

    The interview row is locked, so two submissions of the same answer cannot both pass. A
    question that is not the current one is refused (409), never stored.
    """
    interview = session.scalar(
        _owned(principal, for_update=True).where(InterviewSession.id == interview_id)
    )
    if interview is None:
        return None
    if interview.status != "in_progress":
        raise ConflictError("Cet entretien n'est plus en cours")
    question = current_question(session, interview)
    if question is None or question.id != question_id:
        raise ConflictError("Cette question n'est plus la question courante")

    session.add(
        InterviewAnswer(
            session_id=interview.id,
            question_id=question.id,
            position=interview.current_index,
            question_text=question.text,
            answer_text=answer,
        )
    )
    interview.current_index += 1
    if interview.current_index == len(interview.question_ids):
        interview.status = "completed"
        interview.completed_at = func.now()
    session.commit()
    session.refresh(interview)
    return interview


def abandon_interview(
    session: Session, principal: Principal, interview_id: uuid.UUID
) -> InterviewSession | None:
    interview = session.scalar(
        _owned(principal, for_update=True).where(InterviewSession.id == interview_id)
    )
    if interview is None:
        return None
    if interview.status != "in_progress":
        raise ConflictError("Cet entretien n'est plus en cours")
    interview.status = "abandoned"
    session.commit()
    session.refresh(interview)
    return interview


def answers_of(session: Session, interview: InterviewSession) -> list[InterviewAnswer]:
    """The answers in the order asked; the input of the evaluation (SA-80)."""
    return list(
        session.scalars(
            select(InterviewAnswer)
            .where(InterviewAnswer.session_id == interview.id)
            .order_by(InterviewAnswer.position)
        )
    )


def view(session: Session, interview: InterviewSession) -> dict[str, Any]:
    """The body returned to the candidate: progress and the question to answer now."""
    question = current_question(session, interview)
    return {
        "id": interview.id,
        "application_id": interview.application_id,
        "status": interview.status,
        "progress": {"answered": interview.current_index, "total": len(interview.question_ids)},
        "question": None
        if question is None
        else {
            "id": question.id,
            "position": interview.current_index + 1,
            "text": question.text,
            "topic": question.topic,
            "difficulty": question.difficulty,
        },
        "started_at": interview.started_at,
        "completed_at": interview.completed_at,
    }
