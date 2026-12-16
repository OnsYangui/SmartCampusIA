"""SA-76 — La démarche que l'agent mène pas à pas dans le chat (préinscription, rendez-vous).

L'agent recueille les informations une par une. Ce qu'il a déjà recueilli et la question qu'il
vient de poser sont gardés dans la conversation (`conversations.agent_procedure`), jamais dans
le dossier du candidat : rien n'est enregistré avant sa confirmation explicite (SA-63).

Ce module ne connaît que l'état commun : lire, écrire, effacer, reconnaître « annuler » et une
correction écrite sous la forme « ville : Sousse ».
"""

import re
import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.agent.outils import normalise
from app.models import Conversation

# Les mots qui arrêtent la démarche en cours (au début d'un message court).
ANNULER = re.compile(
    r"^(annule[rz]?|annulation|stop|arrete[rz]?|abandonne[rz]?|laisse[rz]? tomber|cancel|"
    r"الغاء|إلغاء|توقف)\b"
)

# Libellés qu'un candidat peut écrire avant « : » pour corriger une information.
LIBELLES = {
    "program_id": ("formation", "programme", "program", "التكوين"),
    "first_name": ("prenom", "first name", "الاسم"),
    "last_name": ("nom de famille", "nom", "last name", "surname", "اللقب"),
    "birth_date": (
        "date de naissance",
        "naissance",
        "birth date",
        "date of birth",
        "تاريخ الولادة",
    ),
    "phone": ("telephone", "tel", "portable", "phone", "الهاتف"),
    "city": ("ville", "city", "المدينة"),
    "bac_section": ("section du bac", "section", "الشعبة"),
    "bac_average": ("moyenne du bac", "moyenne", "average", "المعدل"),
    "bac_year": ("annee du bac", "annee", "year", "سنة الباكالوريا"),
}
_ALIAS = sorted(
    ((alias, champ) for champ, alias_ in LIBELLES.items() for alias in alias_),
    key=lambda paire: -len(paire[0]),  # « nom de famille » avant « nom »
)


def lire(session: Session, conversation_id: uuid.UUID) -> dict[str, Any] | None:
    conversation = session.get(Conversation, conversation_id)
    return (
        dict(conversation.agent_procedure)
        if conversation and conversation.agent_procedure
        else None
    )


def ecrire(session: Session, conversation_id: uuid.UUID, etat: dict[str, Any]) -> None:
    session.get_one(Conversation, conversation_id).agent_procedure = etat
    session.flush()


def effacer(session: Session, conversation_id: uuid.UUID) -> None:
    conversation = session.get(Conversation, conversation_id)
    if conversation is not None:
        conversation.agent_procedure = None
        session.flush()


def veut_annuler(texte: str) -> bool:
    propre = normalise(texte)
    return len(propre.split()) <= 6 and bool(ANNULER.match(propre))


def correction(texte: str) -> tuple[str, str] | None:
    """« ville : Sousse », « modifier le téléphone : 22 333 444 » -> (city, « Sousse »)."""
    if ":" not in texte:
        return None
    avant, apres = texte.split(":", 1)
    cle = normalise(avant)
    cle = re.sub(r"^(?:modifie[rz]?|corrige[rz]?|change[rz]?|ma|mon|mes|le|la|l'|les)\s+", "", cle)
    cle = re.sub(r"^(?:ma|mon|le|la|l')\s*", "", cle).strip()
    for alias, champ in _ALIAS:
        if cle == alias:
            return (champ, apres.strip()) if apres.strip() else None
    return None
