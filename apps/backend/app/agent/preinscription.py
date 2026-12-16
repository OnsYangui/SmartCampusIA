"""SA-63 — L'opération d'écriture de l'agent : enregistrer la formation choisie en préinscription.

L'agent ne fait jamais l'écriture lui-même. `preparer` vérifie la demande et construit le
récapitulatif que le candidat doit confirmer ; seul `appliquer`, appelé après sa confirmation
explicite (route de confirmation), écrit, en passant par le service de préinscription existant
(SA-74 : brouillon, formation publiée). La suite du dossier se complète dans le formulaire.
"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.outils import non_resolue, trouver_formation
from app.core.security import CANDIDATE, Principal
from app.models import Application, Candidate
from app.services import applications
from app.services.catalog import get_active_program


def _brouillon(session: Session, candidat: Candidate) -> Application | None:
    return session.scalar(
        select(Application).where(
            Application.candidate_id == candidat.id, Application.status == applications.DRAFT
        )
    )


def preparer(session: Session, candidat: Candidate, arguments: dict[str, Any]) -> dict[str, Any]:
    """Le récapitulatif à confirmer, ou ce qui manque pour le construire. N'écrit rien."""
    demande = arguments.get("formation")
    if not demande:
        return {"statut": "informations_manquantes", "manquants": ["formation"]}
    resolution = trouver_formation(session, demande)
    if resolution.formation is None:
        return non_resolue(resolution, demande)
    p = resolution.formation
    brouillon = _brouillon(session, candidat)
    return {
        "statut": "ok",
        "action": "remplacer" if brouillon and brouillon.program_id else "enregistrer",
        "formation": p.name,
        "code": p.code,
        "etablissement": p.institution.code,
        "program_id": str(p.id),
    }


def appliquer(session: Session, candidat: Candidate, arguments: dict[str, Any]) -> dict[str, Any]:
    """Écrit après confirmation : crée ou met à jour le brouillon de préinscription."""
    programme = get_active_program(session, arguments["program_id"])
    if programme is None:  # retirée du catalogue entre le récapitulatif et le clic
        return {"statut": "non_publie", "formation": arguments.get("formation")}
    principal = Principal(user_id=candidat.user_id, role=CANDIDATE, institution_id=None)
    valeurs = {"program_id": programme.id}
    brouillon = _brouillon(session, candidat)
    if brouillon is None:
        brouillon = applications.create_draft(session, principal, valeurs)
    else:
        brouillon = applications.update_draft(session, brouillon, valeurs)
    return {
        "statut": "ok",
        "application_id": str(brouillon.id),
        "formation": programme.name,
        "manquants": applications.missing_fields(session, brouillon),
    }
