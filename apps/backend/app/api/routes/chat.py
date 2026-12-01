from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app.api.visitor import VisitorDep
from app.core.config import Settings, get_settings
from app.core.db import SessionDep
from app.indexing_worker import embedder
from app.models import Conversation, MessageCitation
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ChatSource,
    ChatTurn,
    Citation,
    SourcePassage,
)
from app.services.answering import GroundedAnswer, answer
from app.services.chat import LLMResponseError, LLMTimeoutError, LLMUnavailableError
from app.services.indexing import Embedder
from app.services.memory import (
    EmptyMessageError,
    MessageLimitReachedError,
    MessageTooLongError,
    add_message,
    get_context,
)

router = APIRouter(prefix="/chat", tags=["chat"])
SettingsDep = Annotated[Settings, Depends(get_settings)]
EXCERPT_CHARS = 600


@lru_cache
def get_query_embedder() -> Embedder:
    """One bge-m3 client for the process: its connection stays open between questions."""
    return embedder(get_settings())


QueryEmbedderDep = Annotated[Embedder, Depends(get_query_embedder)]


def _response(result: GroundedAnswer, model: str) -> ChatResponse:
    citations = [Citation(**vars(citation)) for citation in result.citations]
    sources = [
        ChatSource(
            label=f"{c.document_title}, v{c.document_version}"
            + (f", p. {c.page_number}" if c.page_number else ""),
            href=c.source_url,
        )
        for c in result.citations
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
        model=model,
        status=result.status,
        sources=sources,
        citations=citations,
        passages=passages,
    )


@router.post("")
async def chat(
    request: ChatRequest,
    settings: SettingsDep,
    db: SessionDep,
    visitor: VisitorDep,
    embed: QueryEmbedderDep,
) -> ChatResponse:
    """Answers from the official documents, citing them (SA-55).

    `status` is `answered` when the answer cites at least one official passage, `no_evidence`
    when none supports it. 503 / 504 when the language model is unavailable or too slow.
    """
    conversation = db.scalar(
        select(Conversation).where(
            Conversation.id == request.conversation_id,
            Conversation.candidate_id == visitor.id,
        )
    )
    if conversation is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation introuvable")

    context = get_context(db, conversation, settings)
    try:
        add_message(db, conversation, visitor, "candidate", request.message, settings)
    except (EmptyMessageError, MessageTooLongError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except MessageLimitReachedError as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, str(exc)) from exc

    try:
        history = [ChatTurn.model_validate(turn) for turn in context["messages"]]
        result = await answer(db, settings, embed, request.message, history, context["summary"])
    except LLMTimeoutError as exc:
        raise HTTPException(
            status.HTTP_504_GATEWAY_TIMEOUT,
            "Le modèle IA n'a pas répondu dans le délai imparti.",
        ) from exc
    except (LLMUnavailableError, LLMResponseError) as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "L'assistant IA est temporairement indisponible.",
        ) from exc
    message = add_message(db, conversation, visitor, "assistant", result.message, settings)
    # Traceability: which official fragments this answer relied on (message_citations, SA-13).
    db.add_all(
        MessageCitation(message_id=message.id, fragment_id=citation.fragment_id)
        for citation in result.citations
    )
    db.commit()
    return _response(result, settings.ollama_model)
