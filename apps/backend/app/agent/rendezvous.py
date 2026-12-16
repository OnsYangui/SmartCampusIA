"""SA-76 — La réservation d'un rendez-vous d'entretien menée par l'agent dans le chat.

1. L'agent présente les créneaux libres de l'établissement de la formation (SA-75), numérotés.
2. Le candidat répond « 2 », « le premier » ou « vendredi 14h » ; l'agent présente le
   récapitulatif (date, heure, lieu, formation). Rien n'est réservé (SA-63).
3. Le clic « Confirmer » réserve par le service existant (SA-75) : le créneau est bloqué pour
   les autres et la candidature passe à ENTRETIEN_PLANIFIE. Un créneau pris entre-temps est
   refusé proprement.
"""

import re
import uuid
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent import demarches
from app.agent.outils import normalise
from app.core.errors import ConflictError
from app.core.security import CANDIDATE, Principal
from app.models import (
    Application,
    Appointment,
    Candidate,
    Institution,
    InterviewSlot,
    Program,
)
from app.services import appointments
from app.services.applications import get_application

OUTIL = "reserver_entretien"
HEURE_LOCALE = ZoneInfo("Africa/Tunis")
MAX_CRENEAUX = 8
JOURS = (  # lundi = 0, comme datetime.weekday()
    ("lundi", "monday", "الاثنين"),
    ("mardi", "tuesday", "الثلاثاء"),
    ("mercredi", "wednesday", "الاربعاء", "الأربعاء"),
    ("jeudi", "thursday", "الخميس"),
    ("vendredi", "friday", "الجمعة"),
    ("samedi", "saturday", "السبت"),
    ("dimanche", "sunday", "الاحد", "الأحد"),
)
RANGS = {"premier": 1, "1er": 1, "first": 1, "deuxieme": 2, "second": 2, "troisieme": 3}


def local(moment: datetime | str) -> datetime:
    if isinstance(moment, str):
        moment = datetime.fromisoformat(moment)
    return moment.astimezone(HEURE_LOCALE)


def _vue(slot: InterviewSlot) -> dict[str, Any]:
    return {
        "id": str(slot.id),
        "debut": slot.starts_at.isoformat(),
        "fin": slot.ends_at.isoformat(),
        "lieu": slot.location,
    }


def choisir(creneaux: list[dict[str, Any]], texte: str) -> dict[str, Any] | None:
    """Le créneau désigné par le candidat : son numéro, ou son jour et son heure."""
    propre = normalise(texte)
    if "?" in propre:
        return None
    for mot, rang in RANGS.items():
        if re.search(rf"\b{mot}\b", propre) and rang <= len(creneaux):
            return creneaux[rang - 1]
    heure = re.search(r"\b(\d{1,2})\s*(?:h|:)\s*(\d{2})?", propre)
    jour = next((n for n, noms in enumerate(JOURS) if any(x in propre for x in noms)), None)
    date_ = re.search(r"\b(\d{1,2})/(\d{1,2})\b", propre)
    if not (heure or jour is not None or date_):
        seul = re.fullmatch(r"\D*?(\d{1,2})\D*", propre)
        if seul and 1 <= int(seul.group(1)) <= len(creneaux):
            return creneaux[int(seul.group(1)) - 1]
        return None

    def convient(c: dict[str, Any]) -> bool:
        debut = local(c["debut"])
        if heure and debut.hour != int(heure.group(1)):
            return False
        if heure and heure.group(2) and debut.minute != int(heure.group(2)):
            return False
        if jour is not None and debut.weekday() != jour:
            return False
        return not date_ or (debut.day, debut.month) == (int(date_.group(1)), int(date_.group(2)))

    retenus = [c for c in creneaux if convient(c)]
    return retenus[0] if len(retenus) == 1 else None


def comprend(session: Session, etat: dict[str, Any], texte: str) -> bool:
    """Un créneau désigné, pendant la question ou après la carte (changer de créneau)."""
    return bool(etat.get("creneaux") and choisir(etat["creneaux"], texte))


def _candidatures(session: Session, candidat: Candidate) -> list[Application]:
    return list(
        session.scalars(
            select(Application)
            .where(Application.candidate_id == candidat.id)
            .order_by(Application.created_at.desc())
        )
    )


def _formation(session: Session, application: Application) -> str:
    if application.program_id is None:
        return ""
    nom, code = session.execute(
        select(Program.name, Institution.code)
        .join(Institution, Institution.id == Program.institution_id)
        .where(Program.id == application.program_id)
    ).one()
    return f"{nom} ({code})"


def lignes(session: Session, application: Application, c: dict[str, Any]) -> list[dict]:
    debut, fin = local(c["debut"]), local(c["fin"])
    return [
        {"champ": "date", "valeur": debut.strftime("%d/%m/%Y"), "jour": debut.weekday()},
        {"champ": "heure", "valeur": f"{debut:%H:%M} – {fin:%H:%M}"},
        {"champ": "lieu", "valeur": c.get("lieu") or ""},
        {"champ": "formation", "valeur": _formation(session, application)},
    ]


def preparer(session: Session, acteur: Any, arguments: dict[str, Any]) -> dict[str, Any]:
    """Les créneaux libres, ou le récapitulatif du créneau choisi. Ne réserve rien."""
    candidat, conversation_id = acteur.candidat, acteur.conversation_id
    candidatures = _candidatures(session, candidat)
    planifiee = next((a for a in candidatures if a.status == appointments.PLANNED), None)
    if planifiee is not None:
        rdv = session.scalar(
            select(Appointment).where(
                Appointment.application_id == planifiee.id,
                Appointment.status.in_(appointments.ACTIVE),
            )
        )
        slot = session.get(InterviewSlot, rdv.slot_id) if rdv else None
        demarches.effacer(session, conversation_id)
        return {
            "statut": "deja_reserve",
            "debut": slot.starts_at.isoformat() if slot else None,
            "lieu": slot.location if slot else None,
        }
    prete = next((a for a in candidatures if a.status == appointments.READY), None)
    if prete is None:
        demarches.effacer(session, conversation_id)
        return {"statut": "rdv_ferme"}

    etat = demarches.lire(session, conversation_id)
    if not etat or etat.get("outil") != OUTIL or etat.get("application_id") != str(prete.id):
        etat = None
    reponse = arguments.get("reponse") or arguments.get("creneau")
    creneaux = [_vue(s) for s in appointments.available_slots(session, prete)[:MAX_CRENEAUX]]
    if not creneaux:
        demarches.effacer(session, conversation_id)
        return {"statut": "aucun_creneau"}
    # Le numéro se lit dans la liste déjà montrée au candidat, si elle est encore à jour.
    montres = etat["creneaux"] if etat else creneaux
    libres = {c["id"] for c in creneaux}
    choix = choisir(montres, reponse) if reponse else None
    if choix is not None and choix["id"] in libres:
        demarches.ecrire(
            session,
            conversation_id,
            {"outil": OUTIL, "application_id": str(prete.id), "creneaux": montres, "champ": None},
        )
        return {
            "statut": "ok",
            "action": "reserver",
            "lignes": lignes(session, prete, choix),
            "application_id": str(prete.id),
            "slot_id": choix["id"],
            "langue": arguments.get("langue") or "fr",
        }
    demarches.ecrire(
        session,
        conversation_id,
        {"outil": OUTIL, "application_id": str(prete.id), "creneaux": creneaux, "champ": "creneau"},
    )
    return {
        "statut": "creneaux",
        "outil": OUTIL,
        "creneaux": creneaux,
        "formation": _formation(session, prete),
        "invalide": bool(reponse) and etat is not None,
    }


def appliquer(session: Session, candidat: Candidate, arguments: dict[str, Any]) -> dict[str, Any]:
    """Après le clic « Confirmer » : réserve le créneau, s'il est encore libre."""
    principal = Principal(user_id=candidat.user_id, role=CANDIDATE, institution_id=None)
    application = get_application(session, principal, uuid.UUID(arguments["application_id"]))
    if application is None:
        return {"statut": "creneau_pris", "motif": "Demande introuvable"}
    slot = appointments.find_slot(session, application, uuid.UUID(arguments["slot_id"]))
    if slot is None:
        return {"statut": "creneau_pris", "motif": "Créneau introuvable"}
    try:
        appointments.reserve(session, principal, application, slot)
    except ConflictError as exc:
        return {"statut": "creneau_pris", "motif": str(exc)}
    debut = local(slot.starts_at)
    return {
        "statut": "ok",
        "date": debut.strftime("%d/%m/%Y"),
        "heure": debut.strftime("%H:%M"),
        "lieu": slot.location,
    }
