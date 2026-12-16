"""SA-80 — Evaluation of the interview answers and skills report.

For each answer of a completed interview (SA-79), the agent compares the candidate's answer with
the reference answer of the question (SA-78) and grades it on each published criterion of the
question and of the programme, from 0 to 10. The agent proposes, the backend validates (SA-61):
it checks the grading, computes the weighted score of each answer, the overall score and the
level, and gathers the strengths and difficulties. Nothing is decided by the model alone.

An answer is flagged « non évaluable de façon fiable » instead of being graded when it is too
short to be judged, when the agent says it cannot judge it, or when its grading is unusable
(unreadable, a criterion missing or a grade out of range). Such answers never count in the score.
"""

import json
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.errors import ConflictError
from app.core.security import ADMIN, Principal
from app.models import (
    Application,
    Candidate,
    Consent,
    EvaluationCriterion,
    InterviewAnswer,
    InterviewQuestion,
    InterviewReport,
    InterviewSession,
    Program,
    User,
)
from app.services.chat import LLMResponseError, LLMTimeoutError, LLMUnavailableError
from app.services.llm_gate import gate

MIN_ANSWER_WORDS = 3  # below, there is nothing to compare with the reference answer
MAX_EVALUATION_TOKENS = 512
PASSING_SCORE = 60  # an answer at or above is a strength, below a difficulty
LEVELS = ((80, "excellent"), (60, "bon"), (40, "moyen"), (0, "insuffisant"))
UNDETERMINED = "indetermine"
# Used when neither the question nor the programme has a published criterion.
DEFAULT_CRITERION = {
    "id": "reference",
    "label": "Conformité à la réponse de référence",
    "description": "Exactitude et complétude de la réponse par rapport à la réponse attendue.",
    "weight": Decimal(100),
}

EVALUATION_PROMPT = """\
Tu es l'évaluateur d'un entretien d'admission. On te donne une question, la réponse de \
référence, les critères d'évaluation et la réponse du candidat.

Règles :
1. Compare la réponse du candidat à la réponse de référence, critère par critère.
2. Donne à chaque critère une note entière de 0 à 10, avec une justification courte.
3. Ne juge que ce que le candidat a écrit : n'invente rien et ne complète pas sa réponse.
4. Indique un point fort et une difficulté, en une phrase chacun (chaîne vide s'il n'y en a pas).
5. Si la réponse est hors sujet, incompréhensible, sans rapport avec la question, ou si tu ne \
peux pas la juger de façon fiable, mets "fiable": false et explique pourquoi dans "raison".

Réponds uniquement en JSON : {"criteres": [{"id": "...", "note": 0, "justification": "..."}], \
"point_fort": "...", "difficulte": "...", "fiable": true, "raison": ""}."""

EVALUATION_SCHEMA = {
    "type": "object",
    "properties": {
        "criteres": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "note": {"type": "integer"},
                    "justification": {"type": "string"},
                },
                "required": ["id", "note", "justification"],
            },
        },
        "point_fort": {"type": "string"},
        "difficulte": {"type": "string"},
        "fiable": {"type": "boolean"},
        "raison": {"type": "string"},
    },
    "required": ["criteres", "point_fort", "difficulte", "fiable", "raison"],
}


@dataclass(frozen=True)
class Item:
    """One answer to evaluate, with what the agent needs to grade it."""

    position: int
    topic: str | None
    question: str
    reference: str
    answer: str
    criteria: list[dict[str, Any]]


# Model call
def build_evaluation_request(settings: Settings, item: Item) -> dict:
    """The /api/chat body that asks the agent to grade one answer."""
    criteria = "\n".join(
        f"- id={criterion['id']} | {criterion['label']} ({criterion['weight']} %)"
        + (f" : {criterion['description']}" if criterion.get("description") else "")
        for criterion in item.criteria
    )
    content = (
        f"Question : {item.question}\n\n"
        f"Réponse de référence : {item.reference}\n\n"
        f"Critères :\n{criteria}\n\n"
        f"Réponse du candidat : {item.answer}"
    )
    return {
        "model": settings.ollama_model,
        "stream": False,
        "think": False,
        "format": EVALUATION_SCHEMA,
        "keep_alive": settings.ollama_keep_alive,
        "messages": [
            {"role": "system", "content": EVALUATION_PROMPT},
            {"role": "user", "content": content},
        ],
        "options": {
            "temperature": 0,
            "num_predict": MAX_EVALUATION_TOKENS,
            "num_ctx": settings.ollama_num_ctx,
        },
    }


async def ask_model(settings: Settings, item: Item) -> str:
    """The agent's raw JSON grading of one answer."""
    timeout = httpx.Timeout(
        settings.ollama_timeout_seconds,
        connect=min(5.0, settings.ollama_timeout_seconds),
    )
    try:
        async with httpx.AsyncClient(base_url=settings.ollama_base_url, timeout=timeout) as client:
            response = await client.post("/api/chat", json=build_evaluation_request(settings, item))
            response.raise_for_status()
    except httpx.TimeoutException as exc:
        raise LLMTimeoutError from exc
    except httpx.HTTPError as exc:
        raise LLMUnavailableError from exc
    try:
        content = response.json()["message"]["content"]
    except (ValueError, KeyError, TypeError) as exc:
        raise LLMResponseError from exc
    if not isinstance(content, str) or not content.strip():
        raise LLMResponseError("Ollama returned an empty or invalid message")
    return content.strip()


# Validation of the grading
def _unreliable(item: Item, reason: str) -> dict[str, Any]:
    return {
        "position": item.position + 1,
        "topic": item.topic,
        "question": item.question,
        "answer": item.answer,
        "reliable": False,
        "reason": reason,
        "score": None,
        "criteria": [],
        "strength": "",
        "difficulty": "",
    }


def _text(value: Any) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def grade(item: Item, content: str) -> dict[str, Any]:
    """The evaluation of one answer from the agent's JSON, checked by the backend."""
    try:
        data = json.loads(content)
        grades = data["criteres"]
        reliable = data["fiable"]
    except (ValueError, KeyError, TypeError):
        return _unreliable(item, "Évaluation de l'agent illisible")
    if not isinstance(grades, list) or not isinstance(reliable, bool):
        return _unreliable(item, "Évaluation de l'agent illisible")
    if not reliable:
        reason = _text(data.get("raison")) or "L'agent ne peut pas juger cette réponse"
        return _unreliable(item, reason)

    by_id = {str(entry.get("id")): entry for entry in grades if isinstance(entry, dict)}
    results = []
    for criterion in item.criteria:
        entry = by_id.get(str(criterion["id"]))
        note = entry.get("note") if entry else None
        if isinstance(note, bool) or not isinstance(note, int) or not 0 <= note <= 10:
            return _unreliable(item, f"Critère « {criterion['label']} » non noté correctement")
        results.append(
            {
                "id": str(criterion["id"]),
                "label": criterion["label"],
                "weight": float(criterion["weight"]),
                "note": note,
                "justification": _text(entry.get("justification")),
            }
        )
    total_weight = sum(result["weight"] for result in results)
    score = sum(result["note"] * 10 * result["weight"] for result in results) / total_weight
    return {
        "position": item.position + 1,
        "topic": item.topic,
        "question": item.question,
        "answer": item.answer,
        "reliable": True,
        "reason": "",
        "score": round(score, 2),
        "criteria": results,
        "strength": _text(data.get("point_fort")),
        "difficulty": _text(data.get("difficulte")),
    }


async def evaluate(settings: Settings, item: Item) -> dict[str, Any]:
    """One answer graded by the agent, or flagged without calling it when it is too short."""
    if len(item.answer.split()) < MIN_ANSWER_WORDS:
        return _unreliable(item, "Réponse trop courte pour être évaluée")
    async with gate.slot(settings):  # one generation at a time, shared with the chat
        content = await ask_model(settings, item)
    return grade(item, content)


# Synthesis
def level_of(score: float | None) -> str:
    if score is None:
        return UNDETERMINED
    return next(level for threshold, level in LEVELS if score >= threshold)


def _label(evaluation: dict[str, Any]) -> str:
    return evaluation["topic"] or f"Question {evaluation['position']}"


def synthesize(evaluations: list[dict[str, Any]]) -> dict[str, Any]:
    """Overall score, level, strengths, difficulties and criteria averages of the answers."""
    graded = [evaluation for evaluation in evaluations if evaluation["reliable"]]
    unreliable = len(evaluations) - len(graded)
    score = round(sum(e["score"] for e in graded) / len(graded), 2) if graded else None
    level = level_of(score)

    strengths = [
        f"{_label(e)} : {e['strength'] or 'réponse conforme aux attentes'}"
        for e in graded
        if e["score"] >= PASSING_SCORE
    ]
    difficulties = [
        f"{_label(e)} : {e['difficulty'] or 'réponse éloignée de la réponse attendue'}"
        for e in graded
        if e["score"] < PASSING_SCORE
    ]

    notes: dict[str, list[int]] = {}
    for evaluation in graded:
        for criterion in evaluation["criteria"]:
            notes.setdefault(criterion["label"], []).append(criterion["note"])
    criteria = [
        {
            "label": label,
            "average": round(sum(values) * 10 / len(values), 2),
            "answers": len(values),
        }
        for label, values in notes.items()
    ]

    if score is None:
        summary = "Aucune réponse n'a pu être évaluée de façon fiable : niveau indéterminé."
    else:
        summary = f"Niveau {level} ({score:g}/100) sur {len(graded)} réponse(s) évaluée(s)."
    if unreliable:
        summary += (
            f" {unreliable} réponse(s) à revoir par un humain : non évaluable(s) de façon fiable."
        )
    return {
        "overall_score": score,
        "level": level,
        "summary": summary,
        "strengths": strengths,
        "difficulties": difficulties,
        "criteria": criteria,
        "unreliable_count": unreliable,
    }


# Data access
def _criteria_of(session: Session, program_id: uuid.UUID) -> list[EvaluationCriterion]:
    return list(
        session.scalars(
            select(EvaluationCriterion)
            .where(
                EvaluationCriterion.program_id == program_id,
                EvaluationCriterion.status == "published",
                EvaluationCriterion.is_active.is_(True),
            )
            .order_by(EvaluationCriterion.created_at)
        )
    )


def items_of(session: Session, interview: InterviewSession) -> list[Item]:
    """The answers of the interview, each with its question's own and the programme's criteria."""
    rows = session.execute(
        select(InterviewAnswer, InterviewQuestion)
        .join(InterviewQuestion, InterviewQuestion.id == InterviewAnswer.question_id)
        .where(InterviewAnswer.session_id == interview.id)
        .order_by(InterviewAnswer.position)
    ).all()
    criteria = _criteria_of(session, interview.program_id)
    items = []
    for answer, question in rows:
        scope = [c for c in criteria if c.question_id in (None, question.id)]
        items.append(
            Item(
                position=answer.position,
                topic=question.topic,
                question=answer.question_text,  # the wording the candidate saw
                reference=question.reference_answer,
                answer=answer.answer_text,
                criteria=[
                    {
                        "id": str(c.id),
                        "label": c.label,
                        "description": c.description,
                        "weight": c.weight,
                    }
                    for c in scope
                ]
                or [DEFAULT_CRITERION],
            )
        )
    return items


def _scope(principal: Principal) -> Any:
    """Completed interviews of the staff member's institution (all of them for an admin)."""
    query = (
        select(InterviewSession, Candidate, User.email, Program, InterviewReport)
        .join(Application, Application.id == InterviewSession.application_id)
        .join(Candidate, Candidate.id == Application.candidate_id)
        .outerjoin(User, User.id == Candidate.user_id)
        .join(Program, Program.id == InterviewSession.program_id)
        .outerjoin(InterviewReport, InterviewReport.session_id == InterviewSession.id)
        .where(InterviewSession.status == "completed")
    )
    if principal.role != ADMIN:
        query = query.where(Program.institution_id == principal.institution_id)
    return query


def get_completed_interview(
    session: Session, principal: Principal, interview_id: uuid.UUID
) -> InterviewSession | None:
    """A completed interview of the institution; any other one is reported as missing (404)."""
    row = session.execute(_scope(principal).where(InterviewSession.id == interview_id)).first()
    return None if row is None else row[0]


def report_of(session: Session, interview: InterviewSession) -> InterviewReport | None:
    return session.scalar(select(InterviewReport).where(InterviewReport.session_id == interview.id))


def _row(interview, candidate, email, program, report) -> dict[str, Any]:
    return {
        "interview_id": interview.id,
        "candidate": {
            "first_name": candidate.first_name,
            "last_name": candidate.last_name,
            "email": email,
        },
        "program": {"id": program.id, "code": program.code, "name": program.name},
        "completed_at": interview.completed_at,
        "report_level": None if report is None else report.level,
        "overall_score": None if report is None else report.overall_score,
        "unreliable_count": None if report is None else report.unreliable_count,
    }


def list_interviews(
    session: Session, principal: Principal, *, pending: bool | None, offset: int, size: int
) -> tuple[list[dict[str, Any]], int]:
    """Completed interviews with their report, if any; `pending` keeps those without one."""
    query = _scope(principal)
    if pending is True:
        query = query.where(InterviewReport.id.is_(None))
    elif pending is False:
        query = query.where(InterviewReport.id.is_not(None))
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = session.execute(
        query.order_by(InterviewSession.completed_at.desc(), InterviewSession.id)
        .offset(offset)
        .limit(size)
    ).all()
    return [_row(*row) for row in rows], total


# Generation
CONSENT_WITHDRAWN = "Le consentement du candidat est retiré : le rapport ne peut plus être généré"


def _require_active_consent(session: Session, interview: InterviewSession, *, lock: bool) -> None:
    """E3-B3.1 — Refuses (409) once the consent of the application is withdrawn: the answers are
    then redacted, and a new evaluation would overwrite the report with their placeholders.

    With `lock`, the candidate row is share-locked until the end of the transaction: the
    withdrawal locks it for update first thing, so it either has committed before this check
    (which then sees it) or waits until the report is saved, and redacts that report in turn.
    """
    candidate_id, consent_id = session.execute(
        select(Application.candidate_id, Application.consent_id).where(
            Application.id == interview.application_id
        )
    ).one()
    if lock:
        session.execute(
            select(Candidate.id).where(Candidate.id == candidate_id).with_for_update(read=True)
        )
    active = session.scalar(
        select(Consent.id).where(Consent.id == consent_id, Consent.withdrawn_at.is_(None))
    )
    if active is None:
        session.rollback()  # releases the lock
        raise ConflictError(CONSENT_WITHDRAWN)


def _prepare(
    session: Session, interview: InterviewSession, regenerate: bool
) -> tuple[InterviewReport | None, list[Item] | None]:
    """First database step (worker thread): the existing report to return as is, or the answers
    to evaluate after the early consent check."""
    existing = report_of(session, interview)
    if existing is not None and not regenerate:
        return existing, None
    if interview.status != "completed":
        raise ConflictError("Le rapport n'est généré qu'une fois l'entretien terminé")
    _require_active_consent(session, interview, lock=False)  # no model call for nothing
    return existing, items_of(session, interview)


def _save(
    session: Session,
    settings: Settings,
    principal: Principal,
    interview: InterviewSession,
    evaluations: list[dict[str, Any]],
    created: bool,
) -> tuple[InterviewReport, bool]:
    """Last database step (worker thread): consent re-checked under lock, report stored.

    The share lock on the candidate is kept until the commit below: a withdrawal either has
    committed before the check (which then refuses) or waits for this commit."""
    _require_active_consent(session, interview, lock=True)
    values = synthesize(evaluations) | {
        "evaluations": evaluations,
        "model": settings.ollama_model,
        "generated_by": principal.user_id,
        "generated_at": func.now(),
    }

    report = report_of(session, interview)  # it may have been generated meanwhile
    if report is None:
        report = InterviewReport(session_id=interview.id, **values)
        session.add(report)
    else:
        for name, value in values.items():
            setattr(report, name, value)
    try:
        session.commit()
    except IntegrityError:
        # Two generations ended together: the other one is kept.
        session.rollback()
        report = report_of(session, interview)
        if report is None:
            raise
        return report, False
    session.refresh(report)
    return report, created


async def generate_report(
    session: Session,
    settings: Settings,
    principal: Principal,
    interview: InterviewSession,
    *,
    regenerate: bool = False,
) -> tuple[InterviewReport, bool]:
    """The report of the interview, generated now or the existing one; the flag tells if new.

    The model is called once per answer. When it is unreachable, nothing is stored (the route
    answers 503) so that a partial report never replaces a complete one.

    The route is async for the model calls, but database calls block (a lock wait would freeze
    the whole event loop). Each database step therefore runs as one unit in a worker thread
    (E3-B3.2); the awaits between them are sequential, so the session is never used by two
    threads at once, and a cancelled request waits for its running step to finish. Whatever
    goes wrong, the transaction is rolled back at once: this releases any lock and does not
    wait for the session to be closed (a cancelled request skips the dependency's cleanup).
    """
    try:
        existing, items = await run_in_threadpool(_prepare, session, interview, regenerate)
        if items is None:
            return existing, False  # type: ignore[return-value]
        evaluations = [await evaluate(settings, item) for item in items]
        return await run_in_threadpool(
            _save, session, settings, principal, interview, evaluations, existing is None
        )
    except BaseException:
        session.rollback()
        raise


def view_report(report: InterviewReport) -> dict[str, Any]:
    return {
        "interview_id": report.session_id,
        "overall_score": report.overall_score,
        "level": report.level,
        "summary": report.summary,
        "strengths": report.strengths,
        "difficulties": report.difficulties,
        "criteria": report.criteria,
        "evaluations": report.evaluations,
        "unreliable_count": report.unreliable_count,
        "model": report.model,
        "generated_at": report.generated_at,
    }
