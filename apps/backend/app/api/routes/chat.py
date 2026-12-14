import asyncio
import json
import re
import uuid
from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.agents import enrollment
from app.agents.action_log import ExplicitApproval
from app.agents.configuration import ConfigurationUnavailable
from app.agents.policy import (
    Actor,
    ConfirmationExpired,
    ConfirmationInvalid,
    ConfirmationRequired,
    ConfirmationReused,
    ToolPermissionDenied,
    ToolRateLimited,
)
from app.agents.registry import (
    BOOKING_TOOL,
    PREREGISTRATION_TOOL,
    ToolExecutionError,
    ToolUnavailable,
    TurnTools,
)
from app.api.cookies import ACCESS_COOKIE
from app.api.rate_limit import limit_chat
from app.api.routes.sources import document_link
from app.api.security import get_principal
from app.api.visitor import ChatOwnerDep
from app.core.config import Settings, get_settings
from app.core.db import SessionDep
from app.core.security import CANDIDATE, Principal
from app.indexing_worker import embedder
from app.models import (
    Candidate,
    ChatTrace,
    Conversation,
    Document,
    Institution,
    MessageCitation,
)
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ChatSource,
    ChatTurn,
    Citation,
    ConfirmationIn,
    MessageIn,
    SourcePassage,
)
from app.services.answering import GroundedAnswer, answer, language_of
from app.services.chat import LLMResponseError, LLMTimeoutError, LLMUnavailableError
from app.services.indexing import Embedder
from app.services.llm_gate import Busy
from app.services.memory import (
    EmptyMessageError,
    MessageLimitReachedError,
    MessageTooLongError,
    add_message,
    get_context,
)

router = APIRouter(prefix="/chat", tags=["chat"])
stream_router = APIRouter(prefix="/sessions", tags=["chat"])
SettingsDep = Annotated[Settings, Depends(get_settings)]
EXCERPT_CHARS = 600


@lru_cache
def get_query_embedder() -> Embedder:
    """One bge-m3 client for the process: its connection stays open between questions."""
    return embedder(get_settings())


QueryEmbedderDep = Annotated[Embedder, Depends(get_query_embedder)]


def _response(result: GroundedAnswer, settings: Settings) -> ChatResponse:
    citations = [
        Citation(
            **vars(c),
            # A web page has its own address; a PDF opens through /sources, never by its path.
            document_url=None
            if c.source_url or c.document_id is None
            else document_link(settings.api_v1_prefix, c.document_id, c.document_version),
        )
        for c in result.citations
    ]
    sources = [
        ChatSource(
            number=c.number,
            label=c.document_title
            + (f", v{c.document_version}" if c.document_version else "")
            + (f", p. {c.page_number}" if c.page_number else ""),
            href=c.source_url or c.document_url,
        )
        for c in citations
    ]
    passages = [
        SourcePassage(
            number=number,
            document_title=p.document_title,
            document_version=p.document_version,
            page_number=p.page_number,
            section_title=p.section_title,
            excerpt=p.content[:EXCERPT_CHARS],
        )
        for number, p in enumerate(result.passages, start=1)
    ]
    return ChatResponse(
        message=result.message,
        model=settings.ollama_model,
        status=result.status,
        sources=sources,
        citations=citations,
        passages=passages,
        confirmation=result.confirmation,
        procedure=result.procedure,
    )


# Answer to each failure of the model: HTTP status, message, trace code, headers.
FAILURES: dict[type[Exception], tuple[int, str, str, dict[str, str]]] = {
    ConfigurationUnavailable: (
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "Configuration de l’assistant indisponible.",
        "agent_config_error",
        {},
    ),
    ToolPermissionDenied: (403, "Action non autorisée.", "tool_forbidden", {}),
    ToolRateLimited: (
        429,
        "Limite d’appels à l’outil atteinte.",
        "tool_rate_limit",
        {"Retry-After": "60"},
    ),
    ConfirmationRequired: (409, "Confirmation explicite requise.", "confirm_required", {}),
    ConfirmationExpired: (410, "La confirmation a expiré.", "confirm_expired", {}),
    ConfirmationInvalid: (
        409,
        "La confirmation ne correspond pas à l’action.",
        "confirm_invalid",
        {},
    ),
    ConfirmationReused: (409, "Cette confirmation a déjà été utilisée.", "confirm_reused", {}),
    ToolExecutionError: (
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "Le catalogue est temporairement indisponible.",
        "tool_error",
        {},
    ),
    LLMTimeoutError: (
        status.HTTP_504_GATEWAY_TIMEOUT,
        "Le modèle IA n'a pas répondu dans le délai imparti.",
        "timeout",
        {},
    ),
    LLMUnavailableError: (
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "L'assistant IA est temporairement indisponible.",
        "unavailable",
        {},
    ),
    LLMResponseError: (
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "L'assistant IA est temporairement indisponible.",
        "unavailable",
        {},
    ),
    Busy: (
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "L'assistant est très sollicité. Réessayez dans quelques secondes.",
        "busy",
        {"Retry-After": "15"},
    ),
}


def _open(
    db: Session,
    settings: Settings,
    visitor: Candidate,
    conversation_id: uuid.UUID,
    text: str,
) -> tuple[Conversation, list[ChatTurn], str | None]:
    """Checks the conversation belongs to the visitor and records the question."""
    conversation = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id, Conversation.candidate_id == visitor.id
        )
    )
    if conversation is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation introuvable")
    context = get_context(db, conversation, settings)
    turns = context["messages"]
    # "Retry" after a failure: the unanswered question is already stored.
    if turns and turns[-1] == {"role": "user", "content": text.strip()}:
        return conversation, [ChatTurn.model_validate(t) for t in turns[:-1]], context["summary"]
    try:
        add_message(db, conversation, visitor, "candidate", text, settings)
    except (EmptyMessageError, MessageTooLongError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except MessageLimitReachedError as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, str(exc)) from exc
    history = [ChatTurn.model_validate(turn) for turn in context["messages"]]
    return conversation, history, context["summary"]


def _institution(db: Session, question: str, result: GroundedAnswer | None) -> uuid.UUID | None:
    """Institution of the cited documents, else the one named in the question; None if unsure."""
    if result and result.citations:
        found = db.scalars(
            select(Document.institution_id)
            .where(Document.id.in_([c.document_id for c in result.citations]))
            .distinct()
        ).all()
    else:
        words = set(re.findall(r"\w+", question.upper()))
        rows = db.execute(select(Institution.id, Institution.code))
        found = [key for key, code in rows if code.upper() in words]
    return found[0] if len(found) == 1 else None


def _failed(db: Session, settings: Settings, question: str, error: str) -> None:
    db.add(
        ChatTrace(
            error=error,
            language=language_of(question),
            model=settings.ollama_model,
            institution_id=_institution(db, question, None),
        )
    )
    db.commit()


def _record(
    db: Session,
    settings: Settings,
    visitor: Candidate,
    conversation: Conversation,
    result: GroundedAnswer,
    question: str,
) -> ChatResponse:
    message = add_message(db, conversation, visitor, "assistant", result.message, settings)
    # Traceability: which official fragments this answer relied on (message_citations, SA-13).
    db.add_all(
        MessageCitation(message_id=message.id, fragment_id=citation.fragment_id)
        for citation in result.citations
        if citation.fragment_id
    )
    db.add(
        ChatTrace(
            institution_id=_institution(db, question, result),
            status=result.status,
            guard=result.guard,
            language=result.language,
            model=settings.ollama_model,
            passages=len(result.passages),
            citations=len(result.citations),
            retrieval_ms=result.retrieval_ms,
            generation_ms=result.generation_ms,
        )
    )
    db.commit()
    return _response(result, settings)


def _account(request: Request, settings: Settings, visitor: Candidate) -> Principal | None:
    """SA-76 — the signed-in candidate account that owns the conversation, if any.

    Only that account may run the pre-registration and booking tools; an anonymous visitor
    (no account linked yet) gets None and is asked to sign in.
    """
    owner = getattr(visitor, "user_id", None)  # a test double may have no account field
    if owner is None or not request.cookies.get(ACCESS_COOKIE):
        return None
    try:
        principal = get_principal(request, settings)  # also checks the CSRF header
    except HTTPException:
        return None
    if principal.role != CANDIDATE or principal.user_id != owner:
        return None
    return principal


@router.post("", dependencies=[Depends(limit_chat)])
async def chat(
    request: ChatRequest,
    http: Request,
    settings: SettingsDep,
    db: SessionDep,
    visitor: ChatOwnerDep,
    embed: QueryEmbedderDep,
) -> ChatResponse:
    """Answers from the official documents, citing them (SA-55).

    `status` is `answered` when the answer cites at least one official passage. 503 / 504 when
    the language model is unavailable, overloaded or too slow.
    """
    # Database work leaves the event loop free for the other requests (T14).
    conversation, history, summary = await run_in_threadpool(
        _open, db, settings, visitor, request.conversation_id, request.message
    )
    try:
        actor = Actor(conversation.id, visitor.id, conversation.candidate_id)
        account = _account(http, settings, visitor)
        result = await answer(
            db, settings, embed, request.message, history, summary, actor=actor, account=account
        )
    except tuple(FAILURES) as exc:
        code, detail, error, headers = FAILURES[type(exc)]
        if not isinstance(exc, ConfigurationUnavailable):
            await run_in_threadpool(_failed, db, settings, request.message, error)
        raise HTTPException(code, detail, headers=headers) from exc
    return await run_in_threadpool(
        _record, db, settings, visitor, conversation, result, request.message
    )


def _event(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@stream_router.post("/{session_id}/messages", dependencies=[Depends(limit_chat)])
async def stream_message(
    session_id: uuid.UUID,
    payload: MessageIn,
    request: Request,
    settings: SettingsDep,
    db: SessionDep,
    visitor: ChatOwnerDep,
    embed: QueryEmbedderDep,
) -> StreamingResponse:
    """Same answer as POST /chat as server-sent events (SA-5, ADR 0006).

    `stage` (searching, queued, writing), then `final`
    (a ChatResponse, sent only once every check has passed) or `error`.
    Closing the request stops the model.
    """
    conversation, history, summary = await run_in_threadpool(
        _open, db, settings, visitor, session_id, payload.message
    )

    actor = Actor(conversation.id, visitor.id, conversation.candidate_id)
    account = _account(request, settings, visitor)

    async def events() -> AsyncIterator[str]:
        queue: asyncio.Queue[tuple[str, dict] | None] = asyncio.Queue()

        async def emit(name: str, data: dict) -> None:
            await queue.put((name, data))

        task = asyncio.create_task(
            answer(
                db,
                settings,
                embed,
                payload.message,
                history,
                summary,
                emit,
                actor=actor,
                account=account,
            )
        )
        task.add_done_callback(lambda _: queue.put_nowait(None))
        try:
            while (item := await queue.get()) is not None:
                yield _event(*item)
            try:
                result = task.result()
            except tuple(FAILURES) as exc:
                code, detail, error, headers = FAILURES[type(exc)]
                if not isinstance(exc, ConfigurationUnavailable):
                    await run_in_threadpool(_failed, db, settings, payload.message, error)
                payload_error = {"status": code, "message": detail}
                if isinstance(exc, ToolRateLimited):
                    payload_error["retry_after"] = int(headers["Retry-After"])
                yield _event("error", payload_error)
                return
            response = await run_in_threadpool(
                _record, db, settings, visitor, conversation, result, payload.message
            )
            yield _event("final", response.model_dump(mode="json"))
        finally:
            task.cancel()

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        # no-transform: a compressing proxy would hold the events back until the end.
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


def _confirmed(db: Session, settings: Settings, visitor: Candidate, conversation, text: str):
    message = GroundedAnswer("smalltalk", text, language="fr")
    add_message(db, conversation, visitor, "assistant", text, settings)
    db.commit()
    return _response(message, settings)


@stream_router.post(
    "/{session_id}/confirmations/{confirmation_id}", dependencies=[Depends(limit_chat)]
)
async def confirm_action(
    session_id: uuid.UUID,
    confirmation_id: uuid.UUID,
    body: ConfirmationIn,
    request: Request,
    settings: SettingsDep,
    db: SessionDep,
    visitor: ChatOwnerDep,
) -> ChatResponse:
    """SA-76 — the candidate's answer to a summary shown by the agent.

    `accepted: true` runs the action (pre-registration or booking) with the explicit approval:
    the Backend checks again the account, the owner of the resource, that the arguments are the
    ones of the summary, that the confirmation is not expired (5 min) nor used. `false` records
    nothing. The agent's message is added to the conversation and returned.
    """
    principal = _account(request, settings, visitor)
    if principal is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Connectez-vous avec votre compte candidat")
    conversation = db.scalar(
        select(Conversation).where(
            Conversation.id == session_id, Conversation.candidate_id == visitor.id
        )
    )
    if conversation is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation introuvable")
    if body.tool not in (PREREGISTRATION_TOOL, BOOKING_TOOL):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Action inconnue")
    if not body.accepted:
        return await run_in_threadpool(
            _confirmed, db, settings, visitor, conversation, enrollment.CANCELLED
        )

    actor = Actor(conversation.id, visitor.id, conversation.candidate_id, principal)
    try:
        result = await run_in_threadpool(
            TurnTools(db, actor).execute,
            body.tool,
            body.arguments,
            approval=ExplicitApproval(confirmation_id, True),
        )
    except ValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Action invalide") from exc
    except ToolUnavailable as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Démarche désactivée") from exc
    except tuple(FAILURES) as exc:
        code, detail, _, headers = FAILURES[type(exc)]
        raise HTTPException(code, detail, headers=headers) from exc
    text = enrollment.done_message(body.tool, result)
    return await run_in_threadpool(_confirmed, db, settings, visitor, conversation, text)
