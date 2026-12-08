from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, StringConstraints

ChatMessage = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
]


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: ChatMessage


class ChatRequest(BaseModel):
    conversation_id: UUID
    message: ChatMessage


class ChatSource(BaseModel):
    """A cited source as the chat widget lists it; `href` only for a public web page."""

    label: str
    href: str | None = None


class Citation(BaseModel):
    """An official passage the answer cites as [number] (SA-55)."""

    number: int
    document_id: UUID
    document_title: str
    document_version: int
    page_number: int | None
    section_title: str | None
    source_url: str | None


class SourcePassage(BaseModel):
    """An excerpt the model was shown, numbered like the citations."""

    number: int
    document_title: str
    document_version: int
    page_number: int | None
    section_title: str | None
    excerpt: str


class ChatResponse(BaseModel):
    message: str
    model: str
    # answered: grounded in at least one cited official passage; no_evidence: no official source
    # supports a factual answer (the message says so, or is a greeting / clarifying question).
    status: Literal["answered", "no_evidence"] = "no_evidence"
    sources: list[ChatSource] = []
    citations: list[Citation] = []
    passages: list[SourcePassage] = []
