from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

ChatMessage = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
]


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str  # stored history: the visitor limit applies when a message is sent


class MessageIn(BaseModel):
    message: ChatMessage


class ChatRequest(BaseModel):
    conversation_id: UUID
    message: ChatMessage


class ChatSource(BaseModel):
    """A cited source as the chat widget lists it; `href` only for a public web page."""

    number: int  # the [number] used in the answer
    label: str
    href: str | None = None


class Citation(BaseModel):
    """An official passage the answer cites as [number] (SA-55)."""

    number: int
    document_id: UUID | None  # None for a catalogue record
    document_title: str
    document_version: int
    page_number: int | None
    section_title: str | None
    source_url: str | None  # public web page of the source
    # Link to the cited PDF version, served by /sources to a visitor with a chat session.
    document_url: str | None = None


class SourcePassage(BaseModel):
    """An excerpt the model was shown, numbered like the citations."""

    number: int
    document_title: str
    document_version: int
    page_number: int | None
    section_title: str | None
    excerpt: str


class SummaryLine(BaseModel):
    label: str
    value: str
    group: str | None = None  # block of the summary card: Identité, Contact…


class SlotOption(BaseModel):
    """A free interview slot the candidate can click (it sends its number)."""

    number: int
    starts_at: datetime
    day: str  # « Mardi 15 décembre »
    start: str  # « 09:00 », institution time
    end: str
    location: str | None


class ChatProcedure(BaseModel):
    """SA-76 — where the guided procedure stands, for the chat to show it."""

    kind: Literal["preregistration", "interview"]
    done: list[str] = []  # pre-registration: fields already noted
    missing: list[str] = []  # and the ones still asked
    slots: list[SlotOption] = []  # interview: the free slots to choose from


class ChatConfirmation(BaseModel):
    """SA-76 — an action of the agent waiting for the candidate's click on « Confirmer »."""

    id: UUID  # the confirmation issued by the agent (valid 5 minutes, used once)
    tool: str
    action: str  # e.g. « Envoyer la demande de préinscription »
    summary: list[SummaryLine]
    subtitle: str | None = None  # e.g. the programme and its institution
    slot: SlotOption | None = None  # the chosen slot, for a booking
    arguments: dict[str, Any]  # sent back unchanged with the answer; checked by the Backend
    expires_at: datetime


class ConfirmationIn(BaseModel):
    tool: Annotated[str, StringConstraints(max_length=64)]
    arguments: dict[str, Any]
    accepted: bool


class ChatResponse(BaseModel):
    message: str
    model: str
    # answered: grounded in at least one cited official passage; no_evidence: no official source
    # supports a factual answer (the message says so, or is a greeting / clarifying question).
    status: Literal["answered", "no_evidence", "clarification", "smalltalk"] = "no_evidence"
    sources: list[ChatSource] = []
    citations: list[Citation] = []
    passages: list[SourcePassage] = []
    # SA-76: an action of the agent to confirm; the key is only sent when there is one.
    confirmation: ChatConfirmation | None = Field(default=None, exclude_if=lambda v: v is None)
    procedure: ChatProcedure | None = Field(default=None, exclude_if=lambda v: v is None)
