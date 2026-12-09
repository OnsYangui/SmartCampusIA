from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.security import CANDIDATE, INSTITUTION_ROLES, Principal
from app.models import User

VISITOR = "visitor"


class ToolPermissionDenied(Exception):
    pass


class ToolRateLimited(Exception):
    pass


class ConfirmationRequired(Exception):
    pass


class ConfirmationExpired(Exception):
    pass


class ConfirmationInvalid(Exception):
    pass


class ConfirmationReused(Exception):
    pass


@dataclass(frozen=True)
class Actor:
    """Identity established by API authentication, never by tool arguments."""

    conversation_id: UUID
    visitor_id: UUID | None = None
    conversation_owner: UUID | None = None
    principal: Principal | None = None


@dataclass(frozen=True)
class Resource:
    id: UUID
    institution_id: UUID | None = None
    owner_id: UUID | None = None


def current_role(db: Session, principal: Principal) -> str:
    user = db.get(User, principal.user_id, populate_existing=True)
    if (
        user is None
        or not user.is_active
        or user.role != principal.role
        or user.institution_id != principal.institution_id
    ):
        raise ToolPermissionDenied
    return user.role


def authorize_actor(db: Session, actor: Actor | None, roles: frozenset[str]) -> str:
    if actor is None:
        raise ToolPermissionDenied
    if actor.principal is None:
        if actor.visitor_id is None or actor.visitor_id != actor.conversation_owner:
            raise ToolPermissionDenied
        role = VISITOR
    else:
        role = current_role(db, actor.principal)
    if role not in roles:
        raise ToolPermissionDenied
    return role


def authorize_resource(actor: Actor, role: str, resource: Resource) -> None:
    principal = actor.principal
    if principal is None:
        raise ToolPermissionDenied
    if role == CANDIDATE and resource.owner_id != principal.user_id:
        raise ToolPermissionDenied
    if role in INSTITUTION_ROLES and (
        resource.institution_id is None or not principal.can_manage(resource.institution_id)
    ):
        raise ToolPermissionDenied
