"""E2 — Conservation des conversations des visiteurs anonymes (commande de maintenance).

    uv run python -m app.retention                  # simulation : compte, ne supprime rien
    uv run python -m app.retention --days 45        # autre durée (défaut : VISITOR_RETENTION_DAYS)
    uv run python -m app.retention --apply          # supprime vraiment

Un visiteur est supprimé, avec ses conversations, ses messages, ses appels d'outils et ses
demandes de confirmation (les clés étrangères en cascade s'en chargent), s'il est resté inactif
plus longtemps que la durée de conservation et qu'aucun dossier ne dépend de lui. Un candidat
connecté n'est jamais supprimé ; seules ses demandes de confirmation périmées sont closes.
Aucun planificateur : la commande est lancée à la main ou par un outil extérieur. Elle
n'affiche que des nombres.
"""

import argparse
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, exists, func, select
from sqlalchemy.orm import Session

from app.agent import securite
from app.core.config import get_settings
from app.models import (
    AgentConfirmation,
    Application,
    Candidate,
    Consent,
    Conversation,
    EquivalenceRequest,
    Message,
    Notification,
    Profile,
    Recommendation,
    StateTransition,
)

# Ce qui dépend d'un visiteur et n'est pas une simple conversation : on ne le supprime pas.
DEPENDANTS = (
    Application,
    Consent,
    Notification,
    Recommendation,
    EquivalenceRequest,
    Profile,
    StateTransition,
)
BATCH = 200


@dataclass
class Report:
    apply: bool
    days: int
    eligible_visitors: int = 0
    protected_visitors: int = 0
    messages: int = 0
    confirmations: int = 0
    expired_confirmations: int = 0
    deleted_visitors: int = 0


def _visitors(cutoff: datetime):
    """Les visiteurs anonymes inactifs depuis la date limite."""
    return select(Candidate.id).where(
        Candidate.user_id.is_(None), Candidate.last_activity_at < cutoff
    )


def _eligible(cutoff: datetime):
    stmt = _visitors(cutoff)
    for model in DEPENDANTS:
        stmt = stmt.where(~exists().where(model.candidate_id == Candidate.id))
    return stmt


def _count(session: Session, stmt) -> int:
    return session.scalar(select(func.count()).select_from(stmt.subquery())) or 0


def run(session: Session, days: int, apply: bool = False) -> Report:
    settings = get_settings()
    if days < max(1, settings.session_max_lifetime_days):
        raise ValueError("La durée doit dépasser celle d'une session de visiteur")
    now = datetime.now(UTC)
    cutoff = now - timedelta(days=days)
    report = Report(apply=apply, days=days)
    eligible = _eligible(cutoff)
    report.eligible_visitors = _count(session, eligible)
    report.protected_visitors = _count(session, _visitors(cutoff)) - report.eligible_visitors
    conversations = select(Conversation.id).where(Conversation.candidate_id.in_(eligible))
    report.messages = _count(
        session, select(Message.id).where(Message.conversation_id.in_(conversations))
    )
    report.confirmations = _count(
        session,
        select(AgentConfirmation.id).where(AgentConfirmation.conversation_id.in_(conversations)),
    )
    report.expired_confirmations = _count(
        session,
        select(AgentConfirmation.id).where(
            AgentConfirmation.status == "en_attente",
            AgentConfirmation.expires_at <= now,
            AgentConfirmation.conversation_id.not_in(conversations),
        ),
    )
    if not apply:
        return report
    while batch := list(session.scalars(eligible.limit(BATCH))):
        session.execute(delete(Conversation).where(Conversation.candidate_id.in_(batch)))
        session.execute(delete(Candidate).where(Candidate.id.in_(batch)))
        session.commit()
        report.deleted_visitors += len(batch)
    securite.expirer_toutes_perimees(session)
    session.commit()
    return report


def afficher(report: Report) -> str:
    mode = "SUPPRESSION" if report.apply else "SIMULATION (rien n'est supprimé ; --apply pour agir)"
    return "\n".join(
        [
            f"Conservation des visiteurs anonymes : {mode}",
            f"durée de conservation : {report.days} jours",
            f"visiteurs expirés : {report.eligible_visitors}",
            f"visiteurs protégés par un dossier : {report.protected_visitors}",
            f"messages concernés : {report.messages}",
            f"demandes de confirmation concernées : {report.confirmations}",
            f"demandes périmées closes (candidats connectés) : {report.expired_confirmations}",
            f"visiteurs supprimés : {report.deleted_visitors}",
        ]
    )


def parse(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Conservation des conversations anonymes.")
    parser.add_argument("--days", type=int, default=get_settings().visitor_retention_days)
    parser.add_argument("--apply", action="store_true", help="supprime (sinon : simulation)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse(argv)
    from app.core.db import SessionLocal

    with SessionLocal() as session:
        print(afficher(run(session, args.days, args.apply)))


if __name__ == "__main__":
    main()
