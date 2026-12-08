"""T12 — One row per question: how it went, never what was asked or by whom."""

import uuid

from sqlalchemy import ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamped, uuid_pk


class ChatTrace(Timestamped, Base):
    __tablename__ = "chat_traces"
    __table_args__ = (Index("ix_chat_traces_created_at", "created_at"),)  # period filter

    id: Mapped[uuid.UUID] = uuid_pk()
    # Institution the question was about, when it is unambiguous (T23).
    institution_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("institutions.id", ondelete="SET NULL")
    )
    status: Mapped[str | None] = mapped_column(String(20))  # null when the model failed
    error: Mapped[str | None] = mapped_column(String(20))  # timeout, unavailable, busy
    guard: Mapped[str | None] = mapped_column(String(30))
    language: Mapped[str] = mapped_column(String(10))
    model: Mapped[str] = mapped_column(String(100))
    passages: Mapped[int] = mapped_column(Integer, default=0)
    citations: Mapped[int] = mapped_column(Integer, default=0)
    retrieval_ms: Mapped[int] = mapped_column(Integer, default=0)
    generation_ms: Mapped[int] = mapped_column(Integer, default=0)
