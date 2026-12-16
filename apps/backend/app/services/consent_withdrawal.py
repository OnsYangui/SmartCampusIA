"""E3-B — Retrait du consentement et anonymisation du candidat (SA-13, SA-11, RM-13).

Une seule transaction, le candidat et son compte verrouillés (deux demandes simultanées : la
seconde trouve le retrait fait). Dans l'ordre imposé par la base : les dossiers soumis passent à
ABANDONNE (RM-03 refuse toute modification d'un dossier dont le consentement est retiré), puis le
consentement est daté (sans quoi le déclencheur d'identité refuse d'effacer le nom), le nom
et le téléphone sont effacés, les conversations sont supprimées avec ce qui en dépend, puis le
compte est anonymisé (e-mail remplacé, mot de passe invalidé, compte désactivé : ses jetons sont
refusés aussitôt). Le dossier et ses transitions restent, sans identité.

Effacés avec l'identité : ville, date de naissance, texte libre du profil, justification des
recommandations, synthèse du quiz, observations de rendez-vous, réponses brutes d'entretien ;
les notifications en file ne partiront plus.

Pas encore traités, en attente d'une décision (voir le document E3) : les dossiers ADMIS, REFUSE
et INSCRIT (le retrait est refusé tant qu'il en existe un), le texte rédigé par l'agent dans les
rapports d'entretien, les pièces d'équivalence et leurs fichiers (seul le nom d'origine des
fichiers est effacé ; les écritures sur ces dossiers sont refusées ensuite), et les champs
statistiques (section et moyenne du bac, langue préférée, centres d'intérêt).
"""

import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import bindparam, delete, select, text, update
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ForbiddenError
from app.core.passwords import verify_password
from app.core.security import Principal
from app.models import (
    Application,
    Appointment,
    AuditLog,
    Candidate,
    Consent,
    Conversation,
    EquivalenceFile,
    EquivalenceRequest,
    InterviewAnswer,
    InterviewSession,
    Notification,
    Profile,
    Quiz,
    Recommendation,
    User,
)
from app.services import applications

CONFIRMATION = "RETIRER"
DECIDED_STATES = ("ADMIS", "REFUSE", "INSCRIT")  # décision institutionnelle ou juridique en attente
REASON = "Retrait du consentement (RM-13)"  # texte fixe : aucune valeur personnelle dans le journal
REDACTED_TEXT = "Contenu effacé (retrait du consentement)"  # colonnes de texte non nulles


class AuthenticationFailed(Exception):
    """Le mot de passe donné ne correspond pas : rien n'est modifié."""


class PolicyPending(ConflictError):
    """Un dossier ADMIS, REFUSE ou INSCRIT dépend d'une règle non décidée : rien n'est modifié."""


def _anonymise_user(user: User) -> None:
    """E-mail unique non routable, mot de passe invérifiable, compte éteint."""
    user.email = f"anonymise-{uuid.uuid4().hex}@anonymise.invalid"
    user.password_hash = "!" + secrets.token_urlsafe(32)  # pas un condensat valide
    user.is_active = False


_REDACT_EVALUATIONS = text(
    """
    UPDATE interview_reports r SET evaluations = (
        SELECT coalesce(jsonb_agg(
            CASE WHEN jsonb_typeof(e) = 'object' AND e ? 'answer'
                 THEN jsonb_set(e, '{answer}', to_jsonb(CAST(:redacted AS text)))
                 ELSE e END ORDER BY n), '[]'::jsonb)
        FROM jsonb_array_elements(r.evaluations) WITH ORDINALITY AS t(e, n))
    WHERE r.session_id IN (SELECT id FROM interview_sessions WHERE application_id IN :ids)
    """
).bindparams(bindparam("ids", expanding=True))


def _erase_interview_answers(session: Session, application_ids: list[uuid.UUID]) -> None:
    """Les mots du candidat : la réponse brute et sa citation dans l'évaluation du rapport.

    Restent : sessions, questions, positions, notes, niveau, moyennes par critère et rapport.
    Le texte rédigé par l'agent (synthèse, points forts, justifications) attend une décision.
    """
    if not application_ids:
        return
    sessions = select(InterviewSession.id).where(
        InterviewSession.application_id.in_(application_ids)
    )
    session.execute(
        update(InterviewAnswer)
        .where(InterviewAnswer.session_id.in_(sessions))
        .values(answer_text=REDACTED_TEXT)
    )
    session.execute(_REDACT_EVALUATIONS, {"redacted": REDACTED_TEXT, "ids": application_ids})


def _erase_personal_text(
    session: Session, candidate: Candidate, application_ids: list[uuid.UUID]
) -> None:
    """Efface le texte libre rattaché au candidat ; les chiffres, statuts et liens restent."""
    candidate.city = candidate.birth_date = None
    session.execute(
        update(Profile)
        .where(Profile.candidate_id == candidate.id)
        .values(career_goals=None, constraints=None)
    )
    session.execute(
        update(Recommendation)
        .where(Recommendation.candidate_id == candidate.id)
        .values(justification=REDACTED_TEXT)
    )
    session.execute(
        update(Quiz).where(Quiz.application_id.in_(application_ids)).values(summary=None)
    )
    session.execute(
        update(Appointment)
        .where(Appointment.application_id.in_(application_ids))
        .values(observations=None)
    )
    _erase_interview_answers(session, application_ids)
    # Le nom d'origine d'un fichier d'équivalence porte souvent le nom du candidat (RM-13) ; le
    # fichier, son empreinte, ses statistiques et tout le reste du dossier restent (décision E3).
    session.execute(
        update(EquivalenceFile)
        .where(
            EquivalenceFile.request_id.in_(
                select(EquivalenceRequest.id).where(EquivalenceRequest.candidate_id == candidate.id)
            )
        )
        .values(original_name=REDACTED_TEXT)
    )
    # Pas d'état « annulé » pour une notification (il faudrait une migration) : une notification
    # encore en file passe à « failed » et ne sera donc jamais envoyée.
    session.execute(
        update(Notification)
        .where(Notification.candidate_id == candidate.id, Notification.status == "queued")
        .values(status="failed")
    )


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
    _erase_personal_text(session, candidate, [a.id for a in submitted])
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
