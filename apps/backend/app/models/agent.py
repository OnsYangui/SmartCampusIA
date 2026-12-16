"""SA-62, SA-63, SA-67 — Ce que le Backend garde de l'agent du chat.

- `agent_settings` (SA-67) : les outils métier et les sources que le responsable autorise.
  Un outil ou une source absent de la table garde sa valeur par défaut (activé).
- `agent_tool_calls` (SA-62, SA-63) : chaque outil demandé par l'agent, avec son issue. Sert à
  limiter les appels répétitifs et à tracer ce que l'agent a fait.
- `agent_confirmations` (SA-63) : une opération qui modifie des données (préinscription) attend
  ici la confirmation explicite du candidat. Usage unique, durée limitée.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamped, uuid_pk


class AgentSetting(Timestamped, Base):
    __tablename__ = "agent_settings"
    __table_args__ = (CheckConstraint("kind IN ('tool', 'source')", name="kind"),)

    kind: Mapped[str] = mapped_column(String(10), primary_key=True)
    code: Mapped[str] = mapped_column(String(50), primary_key=True)
    enabled: Mapped[bool]
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )


class AgentToolCall(Timestamped, Base):
    __tablename__ = "agent_tool_calls"
    __table_args__ = (
        Index("ix_agent_tool_calls_conversation_id_created_at", "conversation_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE")
    )
    tool: Mapped[str] = mapped_column(String(50))
    # {"champs": [...]} : le nom des arguments reçus, jamais leur valeur (données personnelles).
    arguments: Mapped[dict[str, Any]] = mapped_column(JSONB)
    arguments_hash: Mapped[str] = mapped_column(String(64))  # HMAC SHA-256 à clé du serveur
    # ok, refuse_role, outil_desactive, source_desactivee, limite_atteinte, repetition,
    # confirmation_requise, erreur, etape (une question d'une démarche, SA-76)
    outcome: Mapped[str] = mapped_column(String(30))


class AgentConfirmation(Timestamped, Base):
    __tablename__ = "agent_confirmations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('en_attente', 'confirmee', 'annulee', 'expiree')", name="status"
        ),
        CheckConstraint(
            "(status = 'en_attente') = (decided_at IS NULL)", name="decided_when_closed"
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    tool: Mapped[str] = mapped_column(String(50))
    arguments: Mapped[dict[str, Any]] = mapped_column(JSONB)
    summary: Mapped[dict[str, Any]] = mapped_column(JSONB)  # le récapitulatif montré au candidat
    status: Mapped[str] = mapped_column(String(20), server_default="en_attente")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
