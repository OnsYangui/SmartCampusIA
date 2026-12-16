"""SA-76 — La préinscription menée par l'agent dans le chat, pas à pas.

1. L'agent pose UNE question à la fois pour chaque information obligatoire du formulaire de
   préinscription (SA-74). Ce qui est déjà connu (compte, brouillon, profil d'orientation du
   chat, SA-66) n'est pas redemandé ; le candidat peut corriger (« ville : Sousse ») ou arrêter
   (« annuler »). Ce qui est recueilli reste dans la conversation (`demarches`).
2. Tout est réuni : l'agent présente le récapitulatif ; rien n'est écrit (SA-63).
3. Le candidat clique sur « Confirmer » : `appliquer` enregistre le brouillon puis soumet la
   préinscription par le service existant (SA-74 : campagne ouverte, accord RGPD, état
   PREINSCRIT). Sans campagne ouverte, le brouillon reste enregistré et le motif est dit.
"""

import re
import uuid
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent import demarches
from app.agent.orientation import section_bac
from app.agent.outils import non_resolue, trouver_formation
from app.api.routes.sessions import CONSENT_TEXT_VERSION
from app.core.errors import ConflictError, IncompleteError
from app.core.security import CANDIDATE, Principal
from app.models import Application, Candidate, Conversation, Profile, Program
from app.services import applications
from app.services.catalog import get_active_program

OUTIL = "preinscrire"
# L'ordre des questions : la formation d'abord, puis le formulaire SA-74.
CHAMPS = (
    "program_id",
    "first_name",
    "last_name",
    "birth_date",
    "phone",
    "city",
    "bac_section",
    "bac_average",
    "bac_year",
)
TELEPHONE = re.compile(r"\+?\d[\d ]{7,19}")
DATE = re.compile(r"\b(\d{1,2})[/.\- ](\d{1,2})[/.\- ](\d{4})\b|\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
NOMBRE = re.compile(r"\b(\d{1,2}(?:[.,]\d{1,2})?)\b")
ANNEE = re.compile(r"\b(19\d{2}|20\d{2})\b")
INTRO = re.compile(
    r"^(?:je m'appelle|je suis|mon (?:pre)?nom (?:de famille )?est|j'habite (?:a|à)|"
    r"c'est|my name is|i live in)\s+",
    re.IGNORECASE,
)


def _texte_court(texte: str) -> str | None:
    """Un prénom, un nom ou une ville : quelques mots, sans chiffre ni question."""
    valeur = INTRO.sub("", texte.strip()).strip(" .!,;")
    if not valeur or "?" in valeur or any(c.isdigit() for c in valeur):
        return None
    if len(valeur) > 60 or len(valeur.split()) > 4:
        return None
    return valeur[:1].upper() + valeur[1:]


def _date(texte: str) -> str | None:
    trouve = DATE.search(texte)
    if not trouve:
        return None
    j, m, a, a2, m2, j2 = trouve.groups()
    try:
        valeur = date(int(a or a2), int(m or m2), int(j or j2))
    except ValueError:
        return None
    if not date(1950, 1, 1) <= valeur < date.today():
        return None
    return valeur.isoformat()


def _moyenne(texte: str) -> str | None:
    trouve = NOMBRE.search(texte)
    if not trouve:
        return None
    try:
        valeur = Decimal(trouve.group(1).replace(",", "."))
    except InvalidOperation:
        return None
    return str(valeur) if 0 <= valeur <= 20 else None


def _annee(texte: str) -> str | None:
    trouve = ANNEE.search(texte)
    if not trouve:
        return None
    return trouve.group(1) if 1990 <= int(trouve.group(1)) <= date.today().year else None


def _telephone(texte: str) -> str | None:
    trouve = TELEPHONE.search(texte)
    if not trouve:
        return None
    valeur = " ".join(trouve.group(0).split())
    return valeur if len(re.sub(r"\D", "", valeur)) >= 8 else None


def lire_valeur(session: Session, champ: str, texte: str) -> dict[str, Any]:
    """La valeur d'un champ lue dans la réponse : {"valeurs": {...}} ou un statut d'échec."""
    if champ == "program_id":
        resolution = trouver_formation(session, texte)
        if resolution.formation is None:
            return non_resolue(resolution, texte)
        p = resolution.formation
        return {
            "valeurs": {"program_id": str(p.id), "formation": f"{p.name} ({p.institution.code})"}
        }
    lecteurs = {
        "first_name": _texte_court,
        "last_name": _texte_court,
        "city": _texte_court,
        "birth_date": _date,
        "phone": _telephone,
        "bac_section": section_bac,
        "bac_average": _moyenne,
        "bac_year": _annee,
    }
    valeur = None if "?" in texte else lecteurs[champ](texte)
    return {"valeurs": {champ: valeur}} if valeur else {"statut": "invalide"}


def comprend(session: Session, etat: dict[str, Any], texte: str) -> bool:
    """Le message répond-il à la question posée, ou corrige-t-il une information ?"""
    if demarches.correction(texte):
        return True
    champ = etat.get("champ")
    if not champ or texte.strip().endswith("?"):
        return False
    lu = lire_valeur(session, champ, texte)
    return "valeurs" in lu or lu.get("statut") == "ambigu"


def _deja_soumise(session: Session, candidat: Candidate) -> Application | None:
    return session.scalar(
        select(Application)
        .where(Application.candidate_id == candidat.id, Application.status != applications.DRAFT)
        .order_by(Application.created_at.desc())
        .limit(1)
    )


def _brouillon(session: Session, candidat: Candidate) -> Application | None:
    return session.scalar(
        select(Application).where(
            Application.candidate_id == candidat.id, Application.status == applications.DRAFT
        )
    )


def connus(session: Session, candidat: Candidate, conversation_id: uuid.UUID) -> dict[str, str]:
    """Ce que l'on sait déjà : le compte, le brouillon, le profil d'orientation du chat."""
    valeurs: dict[str, str] = {}
    for champ in applications.CANDIDATE_FIELDS:
        if (v := getattr(candidat, champ)) not in (None, ""):
            valeurs[champ] = v.isoformat() if isinstance(v, date) else str(v)
    profil = session.scalar(select(Profile).where(Profile.candidate_id == candidat.id))
    for champ in applications.PROFILE_FIELDS:
        if profil is not None and (v := getattr(profil, champ)) not in (None, ""):
            valeurs[champ] = str(v)
    brouillon = _brouillon(session, candidat)
    if (
        brouillon
        and brouillon.program_id
        and (p := get_active_program(session, brouillon.program_id))
    ):
        valeurs |= {"program_id": str(p.id), "formation": f"{p.name} ({p.institution.code})"}
    orientation = session.get_one(Conversation, conversation_id).orientation_profile or {}
    if "bac_section" not in valeurs and (section := section_bac(orientation.get("diplome"))):
        valeurs["bac_section"] = section
    if "bac_average" not in valeurs and (
        moyenne := _moyenne(str(orientation.get("moyenne") or ""))
    ):
        valeurs["bac_average"] = moyenne
    return valeurs


def lignes(valeurs: dict[str, str]) -> list[dict[str, str]]:
    """Le récapitulatif, dans l'ordre du formulaire ; le front traduit les libellés."""
    affiche = dict(valeurs)
    if valeurs.get("birth_date"):
        affiche["birth_date"] = date.fromisoformat(valeurs["birth_date"]).strftime("%d/%m/%Y")
    affiche["program_id"] = valeurs.get("formation", "")
    return [{"champ": champ, "valeur": affiche[champ]} for champ in CHAMPS]


def campagne_fermee(session: Session, valeurs: dict[str, str]) -> dict[str, Any] | None:
    """La formation choisie n'a pas de campagne ouverte : inutile de poser les questions.

    Refait à chaque étape, donc aussi au récapitulatif ; le clic « Confirmer » la refait encore
    (`applications.submit`).
    """
    if not valeurs.get("program_id"):
        return None
    programme = get_active_program(session, uuid.UUID(valeurs["program_id"]))
    if programme is None or applications.open_campaign(session, programme.institution_id):
        return None  # une formation retirée est dite à la confirmation, comme avant
    return {
        "statut": "campagne_fermee",
        "formation": programme.name,
        "etablissement": programme.institution.code,
    }


def preparer(session: Session, acteur: Any, arguments: dict[str, Any]) -> dict[str, Any]:
    """La question suivante, ou le récapitulatif à confirmer. N'écrit rien dans le dossier."""
    candidat, conversation_id = acteur.candidat, acteur.conversation_id
    if soumise := _deja_soumise(session, candidat):
        programme = session.get(Program, soumise.program_id) if soumise.program_id else None
        return {
            "statut": "deja_preinscrit",
            "formation": programme.name if programme else "",
            "etat": soumise.status,
        }
    etat = demarches.lire(session, conversation_id)
    if not etat or etat.get("outil") != OUTIL:
        etat = {
            "outil": OUTIL,
            "valeurs": connus(session, candidat, conversation_id),
            "champ": None,
        }
    valeurs = etat["valeurs"]

    # Ce que le candidat vient d'écrire : une correction, la réponse attendue, ou la formation.
    a_lire: tuple[str, str] | None = None
    if reponse := arguments.get("reponse"):
        a_lire = demarches.correction(reponse) or (
            (etat["champ"], reponse) if etat.get("champ") else None
        )
    if a_lire is None and arguments.get("formation"):
        a_lire = ("program_id", arguments["formation"])
    invalide = None
    if a_lire:
        champ, texte = a_lire
        lu = lire_valeur(session, champ, texte)
        if "valeurs" in lu:
            valeurs |= lu["valeurs"]
        elif champ == "program_id" and lu.get("statut") in ("ambigu", "introuvable"):
            etat["champ"] = "program_id"
            demarches.ecrire(session, conversation_id, etat)
            return lu
        else:
            invalide = champ

    if fermee := campagne_fermee(session, valeurs):
        demarches.effacer(session, conversation_id)  # rien à reprendre, rien à confirmer
        return fermee

    manquant = invalide or next((c for c in CHAMPS if not valeurs.get(c)), None)
    etat["champ"] = manquant
    demarches.ecrire(session, conversation_id, etat)
    if manquant:
        faits = sum(1 for c in CHAMPS if valeurs.get(c))
        return {
            "statut": "question",
            "outil": OUTIL,
            "champ": manquant,
            "invalide": invalide is not None,
            "faits": faits,
            "total": len(CHAMPS),
        }
    return {
        "statut": "ok",
        "action": "soumettre",
        "lignes": lignes(valeurs),
        "valeurs": valeurs,
        "langue": arguments.get("langue") or "fr",
    }


def _valeurs_du_formulaire(valeurs: dict[str, str]) -> dict[str, Any]:
    return {
        "first_name": valeurs["first_name"],
        "last_name": valeurs["last_name"],
        "phone": valeurs["phone"],
        "birth_date": date.fromisoformat(valeurs["birth_date"]),
        "city": valeurs["city"],
        "bac_section": valeurs["bac_section"],
        "bac_average": Decimal(valeurs["bac_average"]),
        "bac_year": int(valeurs["bac_year"]),
        "program_id": uuid.UUID(valeurs["program_id"]),
    }


def appliquer(session: Session, candidat: Candidate, arguments: dict[str, Any]) -> dict[str, Any]:
    """Après le clic « Confirmer » : enregistre le brouillon, puis soumet la préinscription."""
    valeurs = arguments["valeurs"]
    formation = valeurs.get("formation", "")
    principal = Principal(user_id=candidat.user_id, role=CANDIDATE, institution_id=None)
    try:
        brouillon = _brouillon(session, candidat)
        if brouillon is None:
            brouillon = applications.create_draft(
                session, principal, _valeurs_du_formulaire(valeurs)
            )
        else:
            brouillon = applications.update_draft(
                session, brouillon, _valeurs_du_formulaire(valeurs)
            )
    except IncompleteError:  # formation retirée du catalogue entre le récapitulatif et le clic
        return {"statut": "non_publie", "formation": formation}
    try:
        applications.submit(
            session, principal, brouillon, consent=True, consent_version=CONSENT_TEXT_VERSION
        )
    except (ConflictError, IncompleteError) as exc:
        # Pas de campagne ouverte, ou déjà candidat : le brouillon reste enregistré.
        return {
            "statut": "brouillon",
            "application_id": str(brouillon.id),
            "formation": formation,
            "motif": str(exc),
        }
    return {"statut": "ok", "application_id": str(brouillon.id), "formation": formation}
