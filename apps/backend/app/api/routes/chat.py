import asyncio
import json
import re
import uuid
from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.agent import routeur
from app.api.rate_limit import limit_chat
from app.api.routes.sources import document_link
from app.api.visitor import ChatOwnerDep
from app.core.config import Settings, get_settings
from app.core.db import SessionDep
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
    MessageIn,
    SourcePassage,
)
from app.services.answering import Emit, GroundedAnswer, answer, language_of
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


def _response(
    result: GroundedAnswer, settings: Settings, tour: routeur.Tour | None = None
) -> ChatResponse:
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
            + (f", v{c.document_version}" if c.document_id and c.document_version else "")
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
        tools=tour.outils if tour else [],
        confirmation=tour.confirmation if tour else None,
    )


# Answer to each failure of the model: HTTP status, message, trace code, headers.
FAILURES: dict[type[Exception], tuple[int, str, str, dict[str, str]]] = {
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
    kept = routeur.a_conserver(conversation, text)  # a form answer is stored without its value
    # "Retry" after a failure: the unanswered question is already stored.
    if turns and turns[-1] == {"role": "user", "content": kept.strip()}:
        return conversation, [ChatTurn.model_validate(t) for t in turns[:-1]], context["summary"]
    try:
        add_message(db, conversation, visitor, "candidate", kept, settings)
    except (EmptyMessageError, MessageTooLongError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except MessageLimitReachedError as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, str(exc)) from exc
    history = [ChatTurn.model_validate(turn) for turn in context["messages"]]
    return conversation, history, context["summary"]


def _institution(db: Session, question: str, result: GroundedAnswer | None) -> uuid.UUID | None:
    """Institution of the cited documents, else the one named in the question; None if unsure."""
    documents = [c.document_id for c in result.citations if c.document_id] if result else []
    if documents:  # a catalogue record (SA-65) has no document
        found = db.scalars(
            select(Document.institution_id).where(Document.id.in_(documents)).distinct()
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
    tour: routeur.Tour,
    question: str,
) -> ChatResponse:
    result = tour.reponse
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
    return _response(result, settings, tour)


async def _reply(
    db: Session,
    settings: Settings,
    embed: Embedder,
    visitor: Candidate,
    conversation: Conversation,
    question: str,
    history: list[ChatTurn],
    summary: str | None,
    emit: Emit | None = None,
) -> routeur.Tour:
    """The agent's turn (SA-62), or the documents alone when AGENT_ENABLED is false."""
    if settings.agent_enabled:
        return await routeur.repondre(
            db, settings, embed, visitor, conversation.id, question, history, summary, emit
        )
    return routeur.Tour(await answer(db, settings, embed, question, history, summary, emit), [])


@router.post("", dependencies=[Depends(limit_chat)])
async def chat(
    request: ChatRequest,
    settings: SettingsDep,
    db: SessionDep,
    visitor: ChatOwnerDep,
    embed: QueryEmbedderDep,
) -> ChatResponse:
    """Answers from the published catalogue and the official documents, citing them.

    The agent (SA-62) picks the tools; `tools` lists them and `confirmation` holds a write that
    waits for the candidate's click (SA-63). `status` is `answered` when the answer cites at
    least one official source. 503 / 504 when the language model is unavailable, overloaded or
    too slow.
    """
    # Database work leaves the event loop free for the other requests (T14).
    conversation, history, summary = await run_in_threadpool(
        _open, db, settings, visitor, request.conversation_id, request.message
    )
    try:
        tour = await _reply(
            db, settings, embed, visitor, conversation, request.message, history, summary
        )
    except tuple(FAILURES) as exc:
        code, detail, error, headers = FAILURES[type(exc)]
        await run_in_threadpool(_failed, db, settings, request.message, error)
        raise HTTPException(code, detail, headers=headers) from exc
    return await run_in_threadpool(
        _record, db, settings, visitor, conversation, tour, request.message
    )


def _event(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@stream_router.post("/{session_id}/messages", dependencies=[Depends(limit_chat)])
async def stream_message(
    session_id: uuid.UUID,
    payload: MessageIn,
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

    async def events() -> AsyncIterator[str]:
        queue: asyncio.Queue[tuple[str, dict] | None] = asyncio.Queue()

        async def emit(name: str, data: dict) -> None:
            await queue.put((name, data))

        task = asyncio.create_task(
            _reply(
                db, settings, embed, visitor, conversation, payload.message, history, summary, emit
            )
        )
        task.add_done_callback(lambda _: queue.put_nowait(None))
        try:
            while (item := await queue.get()) is not None:
                yield _event(*item)
            try:
                tour = task.result()
            except tuple(FAILURES) as exc:
                code, detail, error, _ = FAILURES[type(exc)]
                await run_in_threadpool(_failed, db, settings, payload.message, error)
                yield _event("error", {"status": code, "message": detail})
                return
            response = await run_in_threadpool(
                _record, db, settings, visitor, conversation, tour, payload.message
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
