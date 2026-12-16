"""SA-67 — Les outils métier et les sources que l'agent du chat a le droit d'utiliser.

La liste des outils et des sources est fixée par le code (`agent/outils.py`) : le responsable ne
crée rien, il autorise ou retire. Un outil ou une source sans ligne dans `agent_settings` est
autorisé par défaut. Un outil n'est utilisable que si lui-même et sa source sont autorisés.
Chaque changement est tracé dans `audit_logs` (qui, quand, avant, après).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.agent.outils import OUTILS, SOURCES
from app.core.errors import IncompleteError
from app.core.security import Principal
from app.models import AgentSetting, AuditLog

# Identifiant stable de « la configuration de l'agent » dans le journal d'audit.
ENTITE = uuid.uuid5(uuid.NAMESPACE_URL, "smartcampus:agent-configuration")
OUTIL, SOURCE = "tool", "source"


@dataclass(frozen=True)
class Configuration:
    outils: dict[str, bool]
    sources: dict[str, bool]
    modifiee_le: datetime | None = None

    def utilisable(self, code: str) -> bool:
        """L'outil existe, il est autorisé, et sa source aussi."""
        outil = OUTILS.get(code)
        if outil is None or not self.outils.get(code, False):
            return False
        return outil.source is None or self.sources.get(outil.source, False)


def lire(session: Session) -> Configuration:
    outils = dict.fromkeys(OUTILS, True)
    sources = dict.fromkeys(SOURCES, True)
    modifiee_le = None
    for ligne in session.scalars(select(AgentSetting)):
        cible = outils if ligne.kind == OUTIL else sources
        if ligne.code in cible:  # un outil retiré du code n'est plus proposé
            cible[ligne.code] = ligne.enabled
            modifiee_le = max(filter(None, (modifiee_le, ligne.updated_at)))
    return Configuration(outils, sources, modifiee_le)


def modifier(
    session: Session, principal: Principal, outils: dict[str, bool], sources: dict[str, bool]
) -> Configuration:
    """Applique les changements demandés ; ne trace que ce qui change vraiment."""
    inconnus = [f"outils.{c}" for c in outils if c not in OUTILS]
    inconnus += [f"sources.{c}" for c in sources if c not in SOURCES]
    if inconnus:
        raise IncompleteError("Outil ou source inconnu", inconnus)
    avant = lire(session)
    changements = []
    for kind, demandes, actuels in (
        (OUTIL, outils, avant.outils),
        (SOURCE, sources, avant.sources),
    ):
        for code, active in demandes.items():
            if actuels[code] == active:
                continue
            session.execute(
                insert(AgentSetting)
                .values(kind=kind, code=code, enabled=active, updated_by=principal.user_id)
                .on_conflict_do_update(
                    index_elements=["kind", "code"],
                    set_={
                        "enabled": active,
                        "updated_by": principal.user_id,
                        "updated_at": func.now(),
                    },
                )
            )
            changements.append(
                {"type": kind, "code": code, "avant": actuels[code], "apres": active}
            )
    if changements:
        session.add(
            AuditLog(
                entity_type="agent_configuration",
                entity_id=ENTITE,
                action="agent_configuration_changed",
                actor_type="human",
                actor_user_id=principal.user_id,
                details={"changements": changements},
            )
        )
    session.commit()
    return lire(session)
