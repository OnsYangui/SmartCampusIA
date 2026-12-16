"""SA-74 — Pre-registration service: save a draft, check the required fields, submit.

A candidate keeps one draft (status BROUILLON) that can stay incomplete. Submitting it checks
the required fields, that the chosen programme is still offered (SA-96) and that its institution
has an open admission campaign (status open, today within its dates), records the consent
(RM-03) and moves the application to PREINSCRIT, traced in state_transitions (RM-10). The
academic manager's follow-up board (SA-97) reads these statuses and dates.
"""

import hashlib
import secrets
import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, IncompleteError
from app.core.security import Principal
from app.models import (
    AdmissionCampaign,
    Application,
    Appointment,
    Candidate,
    Consent,
    InterviewSlot,
    Profile,
    Program,
    StateTransition,
    User,
)
from app.services.catalog import get_active_program

DRAFT = "BROUILLON"
SUBMITTED = "PREINSCRIT"
ABANDONED = "ABANDONNE"
FINAL_STATES = ("INSCRIT", "REFUSE", ABANDONED)  # SA-3: nothing follows these states
WITHDRAWAL_REASON = "Désistement du candidat"  # fixed text: no personal value in the journal
CANDIDATE_FIELDS = ("first_name", "last_name", "phone", "birth_date", "city")
PROFILE_FIELDS = ("bac_section", "bac_average", "bac_year")
# Order of the form (SA-89): shown as is in `missing_fields`.
REQUIRED_FIELDS = (*CANDIDATE_FIELDS, *PROFILE_FIELDS, "program_id")


def _candidate(session: Session, principal: Principal) -> Candidate:
    """The candidate record of the signed-in account, created on first use."""
    candidate = session.scalar(select(Candidate).where(Candidate.user_id == principal.user_id))
    if candidate is None:
        # An account created without a visitor session: its own, never reused, session hash.
        token_hash = hashlib.sha256(secrets.token_bytes(32)).hexdigest()
        candidate = Candidate(user_id=principal.user_id, session_id_hash=token_hash)
        session.add(candidate)
        session.flush()
    return candidate


def _profile(session: Session, candidate: Candidate) -> Profile:
    profile = session.scalar(select(Profile).where(Profile.candidate_id == candidate.id))
    if profile is None:
        profile = Profile(candidate_id=candidate.id)
        session.add(profile)
    return profile


def list_applications(session: Session, principal: Principal) -> list[Application]:
    return list(
        session.scalars(
            select(Application)
            .join(Candidate, Candidate.id == Application.candidate_id)
            .where(Candidate.user_id == principal.user_id)
            .order_by(Application.created_at.desc())
        )
    )


def get_application(
    session: Session, principal: Principal, application_id: uuid.UUID
) -> Application | None:
    """Only the candidate's own application: any other one is reported as missing (404)."""
    return session.scalar(
        select(Application)
        .join(Candidate, Candidate.id == Application.candidate_id)
        .where(Application.id == application_id, Candidate.user_id == principal.user_id)
    )


def _check_program(session: Session, values: dict[str, Any]) -> None:
    """SA-96: only a programme that is published and valid today can be chosen."""
    if values.get("program_id") is not None and not get_active_program(
        session, values["program_id"]
    ):
        raise IncompleteError("Cette formation n'est pas proposée actuellement", ["program_id"])


def _apply(session: Session, application: Application, values: dict[str, Any]) -> None:
    candidate = session.get_one(Candidate, application.candidate_id)
    profile = _profile(session, candidate)
    for name, value in values.items():
        if name in CANDIDATE_FIELDS:
            setattr(candidate, name, value)
        elif name in PROFILE_FIELDS:
            setattr(profile, name, value)
        elif name == "program_id":
            application.program_id = value


def create_draft(session: Session, principal: Principal, values: dict[str, Any]) -> Application:
    _check_program(session, values)
    candidate = _candidate(session, principal)
    if session.scalar(
        select(Application.id).where(
            Application.candidate_id == candidate.id, Application.status == DRAFT
        )
    ):
        raise ConflictError("Un brouillon de préinscription existe déjà : modifiez-le")
    application = Application(candidate_id=candidate.id, status=DRAFT)
    session.add(application)
    session.flush()
    _apply(session, application, values)
    session.commit()
    return application


def update_draft(session: Session, application: Application, values: dict[str, Any]) -> Application:
    if application.status != DRAFT:
        raise ConflictError("La demande est déjà soumise : elle ne peut plus être modifiée")
    _check_program(session, values)
    _apply(session, application, values)
    application.updated_at = datetime.now(UTC)  # the draft changed even if only the profile did
    session.commit()
    return application


def missing_fields(session: Session, application: Application) -> list[str]:
    candidate = session.get_one(Candidate, application.candidate_id)
    profile = session.scalar(select(Profile).where(Profile.candidate_id == candidate.id))
    values = {name: getattr(candidate, name) for name in CANDIDATE_FIELDS}
    values |= {name: getattr(profile, name, None) for name in PROFILE_FIELDS}
    values["program_id"] = application.program_id
    return [name for name in REQUIRED_FIELDS if values[name] in (None, "")]


def _active_consent(session: Session, candidate: Candidate) -> Consent | None:
    return session.scalar(
        select(Consent)
        .where(Consent.candidate_id == candidate.id, Consent.withdrawn_at.is_(None))
        .order_by(Consent.accepted_at.desc())
        .limit(1)
    )


def open_campaign(
    session: Session, institution_id: uuid.UUID, today: date | None = None
) -> AdmissionCampaign | None:
    """The institution's campaign that accepts submissions: status open AND today in its window.

    Both days of the window are included, like the validity dates of the published data.
    """
    today = today or date.today()
    return session.scalar(
        select(AdmissionCampaign).where(
            AdmissionCampaign.institution_id == institution_id,
            AdmissionCampaign.status == "open",
            AdmissionCampaign.starts_on <= today,
            AdmissionCampaign.ends_on >= today,
        )
    )


def submit(
    session: Session,
    principal: Principal,
    application: Application,
    *,
    consent: bool,
    consent_version: str,
) -> Application:
    if application.status != DRAFT:
        raise ConflictError("La demande est déjà soumise")
    missing = missing_fields(session, application)
    if missing:
        raise IncompleteError("Champs obligatoires manquants", missing)

    assert application.program_id is not None  # checked by missing_fields
    program = get_active_program(session, application.program_id)
    if program is None:  # unpublished or archived since the draft was saved
        raise IncompleteError(
            "Cette formation n'est plus proposée : choisissez-en une autre", ["program_id"]
        )
    campaign = open_campaign(session, program.institution_id)
    if campaign is None:
        raise ConflictError("Aucune campagne d'admission n'est ouverte pour cet établissement")
    if session.scalar(
        select(Application.id).where(
            Application.candidate_id == application.candidate_id,
            Application.campaign_id == campaign.id,
        )
    ):
        raise ConflictError("Vous avez déjà une candidature pour cette campagne d'admission")

    candidate = session.get_one(Candidate, application.candidate_id)
    accepted = _active_consent(session, candidate)
    if accepted is None:
        if not consent:
            raise IncompleteError(
                "Votre accord pour le traitement de vos données est requis", ["consent"]
            )
        accepted = Consent(
            candidate_id=candidate.id, text_version=consent_version, accepted_at=datetime.now(UTC)
        )
        session.add(accepted)
        session.flush()

    application.campaign_id = campaign.id
    application.consent_id = accepted.id
    application.status = SUBMITTED
    application.submitted_at = datetime.now(UTC)
    session.add(
        StateTransition(
            candidate_id=candidate.id,
            application_id=application.id,
            from_state=DRAFT,
            to_state=SUBMITTED,
            actor_type="human",
            actor_user_id=principal.user_id,
        )
    )
    session.commit()
    return application


def withdraw(
    session: Session, principal: Principal, application: Application
) -> tuple[Application, int]:
    """E3-A — the candidate withdraws (désistement, SA-3 BF-08): the application goes to ABANDONNE.

    Allowed from any non-final state (SA-3), so also from ADMIS. A draft has nothing to withdraw
    and INSCRIT / REFUSE are final (409); an application already ABANDONNE is left as it is. The
    interview appointments still to come are cancelled, which frees their slot. The account, the
    consent and the identity are not touched: this is not a consent withdrawal.
    Returns the application and the number of appointments cancelled.
    """
    application = session.scalars(
        select(Application).where(Application.id == application.id).with_for_update()
    ).one()  # two simultaneous requests: the second one finds it already withdrawn
    if application.status == ABANDONED:
        return application, 0
    if application.status == DRAFT:
        raise ConflictError("Aucune préinscription envoyée : il n'y a rien à retirer")
    if application.status in FINAL_STATES:
        raise ConflictError("Ce dossier est terminé : il ne peut plus être retiré")

    cancelled = abandon(session, application, principal.user_id, WITHDRAWAL_REASON)
    session.commit()
    return application, cancelled


def abandon(session: Session, application: Application, user_id: uuid.UUID, reason: str) -> int:
    """Moves a submitted, non-final application to ABANDONNE, traced in state_transitions (RM-10),
    and cancels its interview appointments still to come. Does not commit: the caller does.
    Returns the number of appointments cancelled."""
    previous = application.status
    application.status = ABANDONED
    session.add(
        StateTransition(
            candidate_id=application.candidate_id,
            application_id=application.id,
            from_state=previous,
            to_state=ABANDONED,
            actor_type="human",
            actor_user_id=user_id,
            reason=reason,
        )
    )
    upcoming = session.scalars(
        select(Appointment)
        .join(InterviewSlot, InterviewSlot.id == Appointment.slot_id)
        .where(
            Appointment.application_id == application.id,
            Appointment.status.in_(("proposed", "accepted")),
            InterviewSlot.starts_at > datetime.now(UTC),
        )
    ).all()
    for appointment in upcoming:
        appointment.status = "cancelled"
    return len(upcoming)


def view(session: Session, application: Application) -> dict[str, Any]:
    """Everything the form and the follow-up board need about one application."""
    candidate = session.get_one(Candidate, application.candidate_id)
    profile = session.scalar(select(Profile).where(Profile.candidate_id == candidate.id))
    program = session.get(Program, application.program_id) if application.program_id else None
    return {
        "id": application.id,
        "status": application.status,
        **{name: getattr(candidate, name) for name in CANDIDATE_FIELDS},
        **{name: getattr(profile, name, None) for name in PROFILE_FIELDS},
        "email": session.scalar(select(User.email).where(User.id == candidate.user_id)),
        "program": program,
        "campaign_id": application.campaign_id,
        "missing_fields": missing_fields(session, application)
        if application.status == DRAFT
        else [],
        "created_at": application.created_at,
        "updated_at": application.updated_at,
        "submitted_at": application.submitted_at,
    }
