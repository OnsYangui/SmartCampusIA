from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.agents import configuration, registry
from app.agents.policy import ToolPermissionDenied, current_role
from app.api.security import require_roles
from app.core.db import SessionDep
from app.core.security import ACADEMIC_MANAGER, ADMIN, Principal
from app.schemas.agent_config import (
    AgentConfigurationOut,
    AgentPatch,
    AgentState,
    ChangedBy,
    EnabledPatch,
    EntryOut,
    SourceId,
    ToolId,
    ToolOut,
)

router = APIRouter(prefix="/manage/agent", tags=["agent-configuration"])
StaffDep = Annotated[Principal, Depends(require_roles(ADMIN, ACADEMIC_MANAGER))]
AdminDep = Annotated[Principal, Depends(require_roles(ADMIN))]


def _verify_staff(session: SessionDep, staff: StaffDep) -> None:
    try:
        current_role(session, staff)
    except ToolPermissionDenied:
        raise HTTPException(403, "Compte ou rôle devenu indisponible.") from None


def _verify_admin(session: SessionDep, admin: AdminDep) -> None:
    _verify_staff(session, admin)


ReadAccess = Annotated[None, Depends(_verify_staff)]
WriteAccess = Annotated[None, Depends(_verify_admin)]


def _present(state: AgentState) -> AgentConfigurationOut:
    tools = [
        ToolOut(
            id=key,
            name=tool.name,
            description=tool.description,
            category=tool.category,
            enabled=state.tool_enabled(key),
            available=registry.tool_available(state, key),
            roles=sorted(tool.roles),
            source_ids=list(tool.sources),
            read_only=tool.write_label is None,
            arguments_schema=tool.arguments.model_json_schema(),
            **state.changes.get(f"tool:{key}", ChangedBy()).model_dump(),
        )
        for key, tool in registry.TOOLS.items()
    ]
    sources = [
        EntryOut(
            id=key,
            name=name,
            description=description,
            category=category,
            enabled=state.source_enabled(key),
            available=state.source_enabled(key) and state.enabled and bool(state.audiences),
            **state.changes.get(f"source:{key}", ChangedBy()).model_dump(),
        )
        for key, (name, description, category) in configuration.SOURCES.items()
    ]
    return AgentConfigurationOut(
        revision=state.revision,
        enabled=state.enabled,
        audiences=state.audiences,
        updated_at=state.updated_at,
        updated_by=state.updated_by,
        tools=tools,
        sources=sources,
    )


def _read(session: SessionDep) -> AgentState:
    try:
        return configuration.read_configuration(session)
    except configuration.ConfigurationUnavailable:
        raise HTTPException(503, "Configuration de l’assistant indisponible.") from None


def _update(session: SessionDep, admin: Principal, patch: AgentPatch) -> AgentConfigurationOut:
    try:
        state = configuration.update_configuration(
            session,
            patch,
            admin.user_id,
            tool_ids=frozenset(registry.TOOLS),
        )
    except configuration.InvalidConfiguration as error:
        raise HTTPException(422, str(error)) from error
    except configuration.ConfigurationUnavailable:
        raise HTTPException(503, "Configuration de l’assistant indisponible.") from None
    return _present(state)


@router.get("/configuration")
def get_configuration(session: SessionDep, _read_access: ReadAccess) -> AgentConfigurationOut:
    return _present(_read(session))


@router.get("/tools")
def list_tools(session: SessionDep, _read_access: ReadAccess) -> list[ToolOut]:
    return _present(_read(session)).tools


@router.get("/sources")
def list_sources(session: SessionDep, _read_access: ReadAccess) -> list[EntryOut]:
    return _present(_read(session)).sources


@router.patch("/configuration")
def patch_configuration(
    payload: AgentPatch, session: SessionDep, admin: AdminDep, _write_access: WriteAccess
) -> AgentConfigurationOut:
    return _update(session, admin, payload)


@router.patch("/tools/{tool_id}")
def patch_tool(
    tool_id: ToolId,
    payload: EnabledPatch,
    session: SessionDep,
    admin: AdminDep,
    _write_access: WriteAccess,
) -> AgentConfigurationOut:
    if tool_id not in registry.TOOLS:
        raise HTTPException(404, "Outil inconnu.")
    return _update(
        session, admin, AgentPatch(revision=payload.revision, tools={tool_id: payload.enabled})
    )


@router.patch("/sources/{source_id}")
def patch_source(
    source_id: SourceId,
    payload: EnabledPatch,
    session: SessionDep,
    admin: AdminDep,
    _write_access: WriteAccess,
) -> AgentConfigurationOut:
    return _update(
        session, admin, AgentPatch(revision=payload.revision, sources={source_id: payload.enabled})
    )
