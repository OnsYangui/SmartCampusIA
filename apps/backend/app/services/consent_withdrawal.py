"""E3-B — Retrait du consentement et anonymisation du candidat (SA-13, SA-11, RM-13).

Une seule transaction, le candidat et son compte verrouillés (deux demandes simultanées : la
seconde trouve le retrait fait). Dans l'ordre imposé par la base : les dossiers soumis passent à
ABANDONNE (RM-03 refuse toute modification d'un dossier dont le consentement est retiré), puis le
consentement est daté (sans quoi le déclencheur d'identité refuse d'effacer le nom), le nom
et le téléphone sont effacés, les conversations sont supprimées avec ce qui en dépend, puis le
compte est anonymisé (e-mail remplacé, mot de passe invalidé, compte désactivé : ses jetons sont
refusés aussitôt). Le dossier et ses transitions restent, sans identité.

Pas encore traités, en attente d'une décision (voir le document E3) : les dossiers ADMIS, REFUSE
et INSCRIT (le retrait est refusé tant qu'il en existe un), les champs libres du profil, les
recommandations et synthèses, les observations d'entretien, les pièces d'équivalence et leurs
fichiers, la date de naissance, la ville et les données statistiques.
"""

import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ForbiddenError
from app.core.passwords import verify_password
from app.core.security import Principal
from app.models import Application, AuditLog, Candidate, Consent, Conversation, User
from app.services import applications

CONFIRMATION = "RETIRER"
DECIDED_STATES = ("ADMIS", "REFUSE", "INSCRIT")  # décision institutionnelle ou juridique en attente
REASON = "Retrait du consentement (RM-13)"  # texte fixe : aucune valeur personnelle dans le journal


class AuthenticationFailed(Exception):
    """Le mot de passe donné ne correspond pas : rien n'est modifié."""


class PolicyPending(ConflictError):
    """Un dossier ADMIS, REFUSE ou INSCRIT dépend d'une règle non décidée : rien n'est modifié."""


def _anonymise_user(user: User) -> None:
    """E-mail unique non routable, mot de passe invérifiable, compte éteint."""
    user.email = f"anonymise-{uuid.uuid4().hex}@anonymise.invalid"
    user.password_hash = "!" + secrets.token_urlsafe(32)  # pas un condensat valide
    user.is_active = False


def withdraw(session: Session, principal: Principal, password: str, confirmation: str) -> str:
    """Retire le consentement du candidat connecté. Renvoie « anonymised », ou « already » si le
    retrait était déjà fait. Lève AuthenticationFailed, PolicyPending ou ForbiddenError."""
    try:
        return _withdraw(session, principal, password, confirmation)
    except Exception:
        session.rollback()
        raise


def _withdraw(session: Session, principal: Principal, password: str, confirmation: str) -> str:
    if confirmation != CONFIRMATION:
        raise ForbiddenError("Confirmation absente ou incorrecte")
    user = session.scalars(
        select(User).where(User.id == principal.user_id).with_for_update()
    ).first()
    candidate = session.scalars(
        select(Candidate).where(Candidate.user_id == principal.user_id).with_for_update()
    ).first()
    if user is None or candidate is None or user.role != "candidate":
        raise ForbiddenError("Compte candidat requis")
    consents = session.scalars(select(Consent).where(Consent.candidate_id == candidate.id)).all()
    active = [c for c in consents if c.withdrawn_at is None]
    if not user.is_active and not active:
        return "already"
    if not verify_password(password, user.password_hash):
        raise AuthenticationFailed

    submitted = session.scalars(
        select(Application).where(Application.candidate_id == candidate.id).with_for_update()
    ).all()
    if any(a.status in DECIDED_STATES for a in submitted):
        raise PolicyPending(
            "Un dossier admis, refusé ou inscrit est concerné : contactez l'établissement"
        )

    for application in submitted:  # before the date: RM-03 refuses any change once consent is gone
        if application.status not in (applications.DRAFT, applications.ABANDONED):
            applications.abandon(session, application, user.id, REASON)
    now = datetime.now(UTC)
    for consent in active:
        consent.withdrawn_at = now
    session.flush()  # dated before the identity is erased: the identity trigger needs it
    candidate.first_name = candidate.last_name = candidate.phone = None
    candidate.session_id_hash = secrets.token_hex(32)  # an old visitor cookie no longer matches
    session.flush()
    session.execute(delete(Conversation).where(Conversation.candidate_id == candidate.id))
    _anonymise_user(user)
    session.add(
        AuditLog(
            entity_type="candidate",
            entity_id=candidate.id,
            action="consent_withdrawn",
            actor_type="human",
            actor_user_id=user.id,
            reason=REASON,
            details={},
        )
    )
    session.commit()
    return "anonymised"
