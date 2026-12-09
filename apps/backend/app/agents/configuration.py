import logging
from datetime import UTC, datetime
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.models import AuditLog
from app.schemas.agent_config import AgentPatch, AgentState, ChangedBy, SourceId

_ENTITY = UUID("56b6811f-9ed7-4848-a0b1-89641cddd1aa")
_LOCK = 0x53413637434F4E46  # SA67CONF, separate from per-conversation quota locks
_ACTION = "agent_configuration_changed"
logger = logging.getLogger(__name__)

# Source identifiers refer to Backend connectors, never to network destinations.
SOURCES: dict[SourceId, tuple[str, str, str]] = {
    "catalogue": ("Catalogue des formations", "Formations et établissements publiés.", "catalogue"),
    "admission": ("Conditions d’admission", "Prérequis publiés et valides.", "catalogue"),
    "fees": ("Tarifs publiés", "Tarifs et périodes validés dans le catalogue.", "catalogue"),
    "rag_documents": ("Documents RAG", "Documents et pages publiés dans l’index.", "documents"),
}


class ConfigurationUnavailable(Exception):
    pass


class InvalidConfiguration(ValueError):
    pass


def read_configuration(db: Session) -> AgentState:
    """Read the latest committed revision directly from the append-only audit table."""
    statement = (
        select(AuditLog.details)
        .where(
            AuditLog.actor_user_id.is_not(None),
            AuditLog.entity_type == "agent_configuration",
            AuditLog.entity_id == _ENTITY,
            AuditLog.action == _ACTION,
        )
        .order_by(AuditLog.details["revision"].as_integer().desc())
        .limit(1)
    )
    try:
        snapshot = db.execute(statement).one_or_none()
        return AgentState.model_validate(snapshot[0]) if snapshot is not None else AgentState()
    except SQLAlchemyError as error:
        db.rollback()
        logger.warning("Impossible de lire la configuration de l’assistant.")
        raise ConfigurationUnavailable from error
    except ValidationError as error:
        logger.warning("Révision de configuration de l’assistant invalide.")
        raise ConfigurationUnavailable from error


def update_configuration(
    db: Session, patch: AgentPatch, user_id: UUID, *, tool_ids: frozenset[str]
) -> AgentState:
    unknown = set(patch.tools) - tool_ids
    if unknown:
        raise InvalidConfiguration(f"Outils inconnus : {', '.join(sorted(unknown))}.")
    if not (
        patch.enabled is not None or patch.audiences is not None or patch.tools or patch.sources
    ):
        raise InvalidConfiguration("Indiquez au moins un paramètre à modifier.")
    try:
        # A writer owns the lock until its snapshot and audit event commit together.
        db.execute(select(func.pg_advisory_xact_lock(_LOCK)))
        current = read_configuration(db)
        if patch.revision != current.revision:
            raise ConflictError("La configuration a changé. Rechargez-la avant de réessayer.")
        enabled = current.enabled if patch.enabled is None else patch.enabled
        audiences = current.audiences if patch.audiences is None else patch.audiences
        if enabled and not audiences:
            raise InvalidConfiguration("Un agent actif doit avoir une catégorie d’utilisateurs.")
        tools = {
            name: value
            for name, value in patch.tools.items()
            if current.tool_enabled(name) != value
        }
        sources = {
            name: value
            for name, value in patch.sources.items()
            if current.source_enabled(name) != value
        }
        if (
            (enabled, audiences) == (current.enabled, current.audiences)
            and not tools
            and not sources
        ):
            db.commit()
            return current

        change = ChangedBy(updated_at=datetime.now(UTC), updated_by=user_id)
        marks = current.changes | {
            **{f"tool:{name}": change for name in tools},
            **{f"source:{name}": change for name in sources},
        }
        updated = AgentState(
            revision=current.revision + 1,
            enabled=enabled,
            audiences=audiences,
            tools=current.tools | tools,
            sources=current.sources | sources,
            changes=marks,
            updated_at=change.updated_at,
            updated_by=change.updated_by,
        )
        db.add(
            AuditLog(
                entity_type="agent_configuration",
                entity_id=_ENTITY,
                action=_ACTION,
                actor_type="human",
                actor_user_id=user_id,
                details=updated.model_dump(mode="json"),
            )
        )
        db.commit()
        return updated
    except (ConflictError, InvalidConfiguration, ConfigurationUnavailable):
        db.rollback()
        raise
    except SQLAlchemyError as error:
        db.rollback()
        raise ConfigurationUnavailable from error
