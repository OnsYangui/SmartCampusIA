"""SA-74 — Pre-registration API of the candidate (SA-5: /applications, BF-05).

POST /applications creates the draft, PATCH /applications/{id} saves it, POST
/applications/{id}/submit sends it. Missing or invalid fields answer 422 with one detail per
field, a submitted application or a closed campaign 409. Reserved to candidate accounts;
another candidate's application answers 404 so that its existence is not revealed (SA-5).
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.routes.sessions import CONSENT_TEXT_VERSION
from app.api.security import Principal, require_roles
from app.core.db import SessionDep
from app.models import Application
from app.schemas.applications import (
    ApplicationIn,
    ApplicationOut,
    SubmitIn,
    WithdrawIn,
    WithdrawOut,
)
from app.services import applications as service

router = APIRouter(prefix="/applications", tags=["applications"])

CandidateDep = Annotated[Principal, Depends(require_roles("candidate"))]


def _own(session: SessionDep, principal: CandidateDep, application_id: uuid.UUID) -> Application:
    application = service.get_application(session, principal, application_id)
    if application is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Demande introuvable")
    return application


OwnApplicationDep = Annotated[Application, Depends(_own)]


def _out(session: SessionDep, application: Application) -> ApplicationOut:
    return ApplicationOut.model_validate(service.view(session, application))


@router.get("")
def list_my_applications(session: SessionDep, principal: CandidateDep) -> list[ApplicationOut]:
    """The candidate's applications, the most recent first (draft included)."""
    return [_out(session, item) for item in service.list_applications(session, principal)]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_draft(
    body: ApplicationIn, session: SessionDep, principal: CandidateDep
) -> ApplicationOut:
    """Starts the pre-registration: a draft that may stay incomplete."""
    values = body.model_dump(exclude_unset=True)
    return _out(session, service.create_draft(session, principal, values))


@router.get("/{application_id}")
def read_application(application: OwnApplicationDep, session: SessionDep) -> ApplicationOut:
    """The application and, for a draft, the required fields still missing."""
    return _out(session, application)


@router.patch("/{application_id}")
def save_draft(
    body: ApplicationIn, application: OwnApplicationDep, session: SessionDep
) -> ApplicationOut:
    """Saves the fields sent; the others keep their value."""
    values = body.model_dump(exclude_unset=True)
    return _out(session, service.update_draft(session, application, values))


@router.post("/{application_id}/submit")
def submit_application(
    body: SubmitIn, application: OwnApplicationDep, session: SessionDep, principal: CandidateDep
) -> ApplicationOut:
    """Checks the required fields and the campaign, then moves the draft to PREINSCRIT."""
    service.submit(
        session, principal, application, consent=body.consent, consent_version=CONSENT_TEXT_VERSION
    )
    return _out(session, application)


@router.post("/{application_id}/withdraw")
def withdraw_application(
    _body: WithdrawIn, application: OwnApplicationDep, session: SessionDep, principal: CandidateDep
) -> WithdrawOut:
    """E3-A — désistement : the application becomes ABANDONNE and the appointments to come are
    cancelled. 409 for a draft or a final state (INSCRIT, REFUSE); already withdrawn is a no-op."""
    application, cancelled = service.withdraw(session, principal, application)
    return WithdrawOut(
        id=application.id, status=application.status, appointments_cancelled=cancelled
    )
