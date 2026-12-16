"""SA-25 — Identification du visiteur à partir du cookie de session."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select

from app.api.cookies import ACCESS_COOKIE
from app.api.security import get_principal
from app.core.config import Settings, get_settings
from app.core.db import SessionDep
from app.models import Candidate
from app.services.sessions import find_active_visitor


def get_visitor(
    request: Request, db: SessionDep, settings: Annotated[Settings, Depends(get_settings)]
) -> Candidate:
    token = request.cookies.get(settings.session_cookie_name)
    visitor = find_active_visitor(db, token, settings)
    if visitor is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session absente ou expirée")
    return visitor


VisitorDep = Annotated[Candidate, Depends(get_visitor)]


def get_chat_owner(
    request: Request, db: SessionDep, settings: Annotated[Settings, Depends(get_settings)]
) -> Candidate:
    """SA-84 — who owns the conversation: the anonymous visitor (cookie), or, once the
    conversation is linked to an account, the signed-in candidate. The conversation goes on
    after the visitor signs in."""
    visitor = find_active_visitor(db, request.cookies.get(settings.session_cookie_name), settings)
    if visitor is not None:
        return visitor
    if request.cookies.get(ACCESS_COOKIE):
        principal = get_principal(request, settings, db)
        if principal.role == "candidate":
            candidate = db.scalar(select(Candidate).where(Candidate.user_id == principal.user_id))
            if candidate is not None:
                return candidate
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session absente ou expirée")


ChatOwnerDep = Annotated[Candidate, Depends(get_chat_owner)]
