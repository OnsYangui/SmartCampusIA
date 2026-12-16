"""SA-26 — Mémoire temporaire des conversations des visiteurs.

Les messages d'une session sont enregistrés, bornés (taille et nombre) et relus par l'agent
sous forme de fenêtre glissante. Ils expirent avec la session (voir services/sessions.py).
"""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Candidate, Conversation, Message
from app.services.guards import is_injection


class EmptyMessageError(ValueError):
    """Le message est vide."""


class MessageTooLongError(ValueError):
    """Le message dépasse message_max_chars."""


class MessageLimitReachedError(Exception):
    """Le visiteur a atteint session_max_messages."""


def add_message(
    db: Session,
    conversation: Conversation,
    visitor: Candidate,
    sender: str,
    content: str,
    settings: Settings,
    language: str | None = None,
) -> Message:
    """Enregistre un message ('candidate' ou 'assistant') et prolonge la session."""
    clean = content.strip()
    if not clean:
        raise EmptyMessageError("Message vide")
    # The limit guards what a visitor sends; a list of records may be longer.
    if sender == "candidate" and len(clean) > settings.message_max_chars:
        raise MessageTooLongError(f"Message trop long (maximum {settings.message_max_chars})")
    if sender == "candidate":
        sent = db.scalar(
            select(func.count())
            .select_from(Message)
            .where(Message.conversation_id == conversation.id, Message.sender == "candidate")
        )
        if sent >= settings.session_max_messages:
            raise MessageLimitReachedError("Limite de messages atteinte pour cette session")

    now = datetime.now(UTC)
    message = Message(
        conversation_id=conversation.id,
        sender=sender,
        content=clean,
        language=language,
        # Horloge réelle de PostgreSQL : now() est figé pendant toute une transaction.
        created_at=func.clock_timestamp(),
    )
    db.add(message)
    conversation.last_message_at = now
    visitor.last_activity_at = now  # un visiteur actif garde sa session
    db.commit()
    db.refresh(message)
    return message


# E1 — What the history keeps of a candidate's answer to the pre-registration form.
FORM_ANSWER_MASK = "[Réponse au formulaire"


def form_answer_placeholder(label: str) -> str:
    """The answer itself lives only in the procedure in progress, then in the confirmed file."""
    return f"{FORM_ANSWER_MASK} : {label} — non conservée]"


SUMMARY_MAX_CHARS = 600  # about 200 tokens: the excerpts keep their room
SUMMARY_QUESTION_CHARS = 120
RECENT_QUESTIONS = 2  # still readable in the history itself


def summarize(questions: list[str]) -> str | None:
    """The visitor's earlier questions, newest kept first when space runs out.

    Copied, not rewritten by a model: nothing can be invented, and it costs no generation.
    """
    kept: list[str] = []
    size = 0
    for question in reversed(questions):
        line = " ".join(question.split())[:SUMMARY_QUESTION_CHARS]
        if is_injection(question) or question.startswith(FORM_ANSWER_MASK):
            continue
        if size + len(line) > SUMMARY_MAX_CHARS:
            break
        kept.append(line)
        size += len(line) + 3
    return "Questions posées plus tôt : " + " | ".join(reversed(kept)) if kept else None


def get_context(db: Session, conversation: Conversation, settings: Settings) -> dict[str, Any]:
    """Résumé et derniers messages, dans l'ordre chronologique, au format de l'agent."""
    recent = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.desc())
        .limit(settings.memory_window_messages)
    ).all()
    # Older questions may fall out of the window or of the token budget: keep their gist.
    asked = db.scalars(
        select(Message.content)
        .where(Message.conversation_id == conversation.id, Message.sender == "candidate")
        .order_by(Message.created_at)
    ).all()
    return {
        "summary": conversation.summary or summarize(list(asked[:-RECENT_QUESTIONS])),
        "messages": [
            {"role": "user" if m.sender == "candidate" else "assistant", "content": m.content}
            for m in reversed(recent)
        ],
    }
