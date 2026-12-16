"""SA-67 et SA-63 — API de l'agent du chat.

GET /agent/configuration : les outils métier prédéfinis et les sources, avec leur état.
PATCH /agent/configuration : autoriser ou retirer des outils et des sources (tracé dans l'audit).
Réservé aux responsables académiques et aux administrateurs (SA-67).

POST /sessions/{id}/confirmations/{confirmation_id} : le candidat connecté confirme ou annule
l'opération que l'agent lui a proposée dans le chat (SA-63). Rien n'est écrit sans ce clic.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app.agent import configuration, securite
from app.agent.outils import OUTILS, SOURCES
from app.api.security import CatalogManagerDep, SettingsDep, require_catalog_manager
from app.api.visitor import ChatOwnerDep
from app.core.db import SessionDep
from app.models import Conversation
from app.schemas.agent import (
    AgentConfigurationOut,
    AgentConfigurationPatch,
    AgentSource,
    AgentTool,
    ConfirmationDecision,
    ConfirmationOut,
)
from app.services.memory import add_message

router = APIRouter(prefix="/agent", tags=["agent"], dependencies=[Depends(require_catalog_manager)])


def _vue(config: configuration.Configuration) -> AgentConfigurationOut:
    return AgentConfigurationOut(
        tools=[
            AgentTool(
                code=o.code,
                name=o.nom,
                description=o.description,
                source=o.source,
                roles=sorted(o.roles),
                writes=o.ecriture,
                enabled=config.outils[o.code],
                usable=config.utilisable(o.code),
            )
            for o in OUTILS.values()
        ],
        sources=[
            AgentSource(
                code=code,
                description=description,
                enabled=config.sources[code],
                tools=[o.code for o in OUTILS.values() if o.source == code],
            )
            for code, description in SOURCES.items()
        ],
        updated_at=config.modifiee_le,
    )


@router.get("/configuration")
def read_configuration(session: SessionDep) -> AgentConfigurationOut:
    """Les outils et sources que l'agent peut utiliser."""
    return _vue(configuration.lire(session))


@router.patch("/configuration")
def update_configuration(
    patch: AgentConfigurationPatch, session: SessionDep, principal: CatalogManagerDep
) -> AgentConfigurationOut:
    """Autorise ou retire les outils et sources cités ; 422 pour un code inconnu."""
    return _vue(configuration.modifier(session, principal, patch.tools, patch.sources))


confirmations_router = APIRouter(prefix="/sessions", tags=["chat"])


def _message(attente) -> str:
    if attente.status == "annulee":
        return "D'accord, je n'ai rien enregistré."
    resultat = attente.result or {}
    if resultat.get("statut") != "ok":
        return "Cette formation n'est plus proposée : rien n'a été enregistré."
    texte = f"C'est enregistré : « {resultat['formation']} » est dans votre préinscription."
    if resultat.get("manquants"):
        texte += " Complétez les informations restantes depuis votre espace candidat."
    return texte


@confirmations_router.post("/{session_id}/confirmations/{confirmation_id}")
def decide_confirmation(
    session_id: uuid.UUID,
    confirmation_id: uuid.UUID,
    decision: ConfirmationDecision,
    session: SessionDep,
    owner: ChatOwnerDep,
    settings: SettingsDep,
) -> ConfirmationOut:
    """Confirme (`accepted: true`) ou annule l'opération proposée. Usage unique.

    403 sans compte candidat, 404 si la demande n'est pas dans cette conversation, 409 si elle
    est déjà traitée, expirée ou plus autorisée.
    """
    if owner.user_id is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Connectez-vous avec votre compte candidat")
    conversation = session.scalar(
        select(Conversation).where(
            Conversation.id == session_id, Conversation.candidate_id == owner.id
        )
    )
    if conversation is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation introuvable")
    try:
        attente = securite.decider(
            session,
            configuration.lire(session),
            owner,
            conversation.id,
            confirmation_id,
            decision.accepted,
        )
    except securite.ConfirmationImpossible as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    if attente is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Demande introuvable")
    message = _message(attente)
    add_message(session, conversation, owner, "assistant", message, settings)
    return ConfirmationOut(
        id=str(attente.id), status=attente.status, message=message, result=attente.result
    )
