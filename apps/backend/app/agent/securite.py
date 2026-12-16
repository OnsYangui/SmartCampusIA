"""SA-63 — Le Backend vérifie chaque action de l'agent avant de l'exécuter.

Le modèle propose un outil ; c'est toujours ce module qui décide, dans cet ordre :
1. l'outil existe et le responsable l'autorise, ainsi que sa source (SA-67) ;
2. le rôle de la personne le permet (visiteur anonyme ou candidat connecté) ;
3. les appels restent bornés : outils par question, appels par minute dans la conversation,
   et pas plus de N fois le même outil avec les mêmes arguments (appels répétitifs) ;
4. une opération qui modifie des données n'est jamais exécutée ici : elle devient une
   confirmation en attente, que seul le candidat valide par la route de confirmation
   (usage unique, durée limitée, liée à sa conversation).
Chaque décision est tracée dans `agent_tool_calls`, sans valeur saisie par le candidat : la trace
garde l'outil, l'issue, le nom des champs reçus et une empreinte à clé (voir `empreinte`).
"""

import hashlib
import hmac
import json
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agent import demarches, orientation, preinscription, rendezvous
from app.agent.configuration import Configuration
from app.agent.outils import CANDIDAT, FONCTIONS, OUTILS, VISITEUR
from app.core.config import Settings, get_settings
from app.models import AgentConfirmation, AgentToolCall, Candidate

logger = logging.getLogger(__name__)

# Opérations d'écriture (SA-76) : préparer pas à pas, sans rien écrire dans le dossier, puis
# appliquer après la confirmation du candidat.
ECRITURES = {
    "preinscrire": (preinscription.preparer, preinscription.appliquer),
    "reserver_entretien": (rendezvous.preparer, rendezvous.appliquer),
}
# La recherche dans les documents est lancée par le message du candidat, pas par une boucle du
# modèle : y répondre deux fois la même question est légitime (nouvel essai après une panne,
# reformulation ratée). Elle reste bornée par les appels du tour et par minute (ci-dessous) et par
# la limite de débit de la route du chat ; seule la limite d'appels identiques ne s'y applique pas.
SANS_LIMITE_D_IDENTIQUES = frozenset({"rechercher_documents"})
# La trace d'un appel : une question d'une démarche (SA-76) est une « etape ».
ISSUES = {"confirmation_requise": "confirmation_requise", "question": "etape", "creneaux": "etape"}


@dataclass
class Acteur:
    """Pour qui l'agent agit, dans quelle conversation, et combien d'outils pour cette question."""

    candidat: Candidate
    conversation_id: uuid.UUID
    outils_appeles: int = 0

    @property
    def role(self) -> str:
        return CANDIDAT if self.candidat.user_id else VISITEUR


def empreinte(arguments: dict[str, Any]) -> str:
    """Reconnaît deux appels identiques sans garder leur contenu.

    L'empreinte est calculée avec une clé du serveur : un simple SHA-256 d'un numéro de
    téléphone ou d'une date de naissance se retrouve en essayant toutes les valeurs possibles.
    """
    texte = json.dumps(arguments, sort_keys=True, ensure_ascii=False, default=str)
    cle = b"agent-tool-calls:" + get_settings().jwt_secret.encode()
    return hmac.new(cle, texte.encode(), hashlib.sha256).hexdigest()


def _champs(arguments: dict[str, Any]) -> dict[str, Any]:
    """Ce que la trace garde d'un appel : le nom des champs reçus, jamais leur valeur."""
    return {"champs": sorted(arguments)}


def _nettoyer(code: str, arguments: dict[str, Any] | None) -> dict[str, Any]:
    """Seuls les arguments déclarés pour l'outil, sans valeur vide."""
    prevus = OUTILS[code].arguments if code in OUTILS else ()
    return {k: v for k, v in (arguments or {}).items() if k in prevus and v not in (None, "")}


def refus(
    session: Session, settings: Settings, config: Configuration, acteur: Acteur, code: str, h: str
) -> str | None:
    """La raison du refus, ou None si l'outil peut être exécuté."""
    outil = OUTILS.get(code)
    if outil is None:
        return "outil_inconnu"
    if not config.outils.get(code, False):
        return "outil_desactive"
    if not config.utilisable(code):
        return "source_desactivee"
    if acteur.role not in outil.roles:
        return "refuse_role"
    if acteur.outils_appeles >= settings.agent_max_tools_per_question:
        return "limite_atteinte"
    maintenant = datetime.now(UTC)
    recents = select(func.count()).where(AgentToolCall.conversation_id == acteur.conversation_id)
    # Les étapes d'une démarche (SA-76) ne comptent pas : une réponse au formulaire n'appelle
    # pas le modèle et n'écrit rien ; seule la confirmation finale écrit.
    par_minute = session.scalar(
        recents.where(
            AgentToolCall.created_at > maintenant - timedelta(minutes=1),
            AgentToolCall.outcome != "etape",
        )
    )
    if par_minute >= settings.agent_max_tool_calls_per_minute:
        return "limite_atteinte"
    if code in SANS_LIMITE_D_IDENTIQUES:
        return None
    identiques = session.scalar(
        recents.where(
            AgentToolCall.tool == code,
            AgentToolCall.arguments_hash == h,
            AgentToolCall.outcome.in_(("ok", "confirmation_requise")),
            AgentToolCall.created_at
            > maintenant - timedelta(minutes=settings.agent_identical_window_minutes),
        )
    )
    if identiques >= settings.agent_max_identical_calls:
        return "repetition"
    return None


def _tracer(session: Session, acteur: Acteur, code: str, arguments: dict, h: str, issue: str):
    session.add(
        AgentToolCall(
            conversation_id=acteur.conversation_id,
            tool=code,
            arguments=_champs(arguments),
            arguments_hash=h,
            outcome=issue,
        )
    )
    session.commit()


def autoriser(
    session: Session,
    settings: Settings,
    config: Configuration,
    acteur: Acteur,
    code: str,
    question: str,
) -> str | None:
    """Pour un outil exécuté hors de ce module (le RAG) : mêmes contrôles, même trace."""
    arguments = {"question": question[:200]}
    h = empreinte(arguments)
    raison = refus(session, settings, config, acteur, code, h)
    acteur.outils_appeles += 1
    _tracer(session, acteur, code, arguments, h, raison or "ok")
    return raison


def executer(
    session: Session,
    settings: Settings,
    config: Configuration,
    acteur: Acteur,
    code: str,
    arguments: dict[str, Any] | None,
) -> dict[str, Any]:
    """Seul point d'entrée vers les outils métier : vérifie, exécute ou met en attente, trace."""
    arguments = _nettoyer(code, arguments)
    h = empreinte(arguments)
    raison = refus(session, settings, config, acteur, code, h)
    acteur.outils_appeles += 1
    if raison:
        _tracer(session, acteur, code, arguments, h, raison)
        return {"statut": raison}
    try:
        if code == "orienter_candidat":  # SA-66 : le profil se complète au fil de la conversation
            resultat = orientation.orienter(
                session, orientation.fusionner(session, acteur.conversation_id, arguments)
            )
        elif code in ECRITURES:
            resultat = _mettre_en_attente(session, settings, acteur, code, arguments)
        else:
            resultat = FONCTIONS[code](session, arguments)
    except Exception:
        session.rollback()
        logger.exception("Outil %s en échec", code)
        _tracer(session, acteur, code, arguments, h, "erreur")
        return {"statut": "erreur"}
    issue = ISSUES.get(resultat["statut"], "ok")
    _tracer(session, acteur, code, arguments, h, issue)
    return resultat


def _clore(attente: AgentConfirmation, statut: str, quand: datetime) -> None:
    """Décision prise : la demande ne garde que l'action et la langue de la réponse.

    Le dossier (arguments, récapitulatif) ne sert qu'à exécuter ce que le candidat a vu ;
    ce qui a été fait reste dans `result`, dans les tables métier et dans la trace HMAC.
    """
    attente.status, attente.decided_at = statut, quand
    attente.arguments = {
        cle: attente.arguments[cle] for cle in ("action", "langue") if cle in attente.arguments
    }
    attente.summary = {"action": attente.summary.get("action")}


def annuler_demandes(session: Session, conversation_id: uuid.UUID, code: str) -> None:
    """Les demandes en attente de cette opération sont annulées et ne gardent plus le dossier."""
    maintenant = datetime.now(UTC)
    for ancienne in session.scalars(
        select(AgentConfirmation).where(
            AgentConfirmation.conversation_id == conversation_id,
            AgentConfirmation.tool == code,
            AgentConfirmation.status == "en_attente",
        )
    ):
        _clore(ancienne, "annulee", maintenant)
    session.flush()


def _expirer_perimees(session: Session, conversation_id: uuid.UUID) -> None:
    """Les demandes dont le délai est passé sont closes, quelle que soit l'opération."""
    maintenant = datetime.now(UTC)
    for perimee in session.scalars(
        select(AgentConfirmation).where(
            AgentConfirmation.conversation_id == conversation_id,
            AgentConfirmation.status == "en_attente",
            AgentConfirmation.expires_at <= maintenant,
        )
    ):
        _clore(perimee, "expiree", maintenant)


def expirer_toutes_perimees(session: Session) -> int:
    """Maintenance (E2) : clôt toutes les demandes dont le délai est passé, quelle que soit la
    conversation, et leur retire le dossier. Renvoie leur nombre."""
    maintenant = datetime.now(UTC)
    perimees = session.scalars(
        select(AgentConfirmation).where(
            AgentConfirmation.status == "en_attente", AgentConfirmation.expires_at <= maintenant
        )
    ).all()
    for perimee in perimees:
        _clore(perimee, "expiree", maintenant)
    session.flush()
    return len(perimees)


def _mettre_en_attente(
    session: Session, settings: Settings, acteur: Acteur, code: str, arguments: dict[str, Any]
) -> dict[str, Any]:
    """Écriture demandée : rien n'est écrit, le candidat reçoit un récapitulatif à confirmer."""
    preparer, _ = ECRITURES[code]
    recapitulatif = preparer(session, acteur, arguments)
    if recapitulatif["statut"] != "ok":
        return recapitulatif  # question suivante, créneaux à choisir, formation ambiguë…
    # Une seule demande en attente par opération et par conversation : la nouvelle remplace.
    _expirer_perimees(session, acteur.conversation_id)
    annuler_demandes(session, acteur.conversation_id, code)
    attente = AgentConfirmation(
        conversation_id=acteur.conversation_id,
        tool=code,
        arguments=recapitulatif,
        summary={"action": recapitulatif["action"], "lignes": recapitulatif["lignes"]},
        expires_at=datetime.now(UTC) + timedelta(minutes=settings.agent_confirmation_minutes),
    )
    session.add(attente)
    session.flush()
    return {
        "statut": "confirmation_requise",
        "confirmation": {
            "id": str(attente.id),
            "outil": code,
            "recapitulatif": attente.summary,
            "expire_le": attente.expires_at.isoformat(),
        },
    }


class ConfirmationImpossible(Exception):
    """Déjà utilisée, annulée, expirée, ou plus autorisée : rien n'est écrit (409)."""


def _echec(session: Session, confirmation_id: uuid.UUID) -> None:
    """L'opération a levé une erreur. Ce qu'elle n'a pas validé est annulé ; si le service avait
    déjà validé sa transaction, la demande est close (jamais rejouée) et n'garde pas le dossier."""
    session.rollback()
    attente = session.scalar(
        select(AgentConfirmation).where(AgentConfirmation.id == confirmation_id).with_for_update()
    )
    if attente is not None and attente.status == "confirmee" and attente.result is None:
        attente.result = {"statut": "erreur"}
        _clore(attente, "confirmee", attente.decided_at or datetime.now(UTC))
        session.commit()


def decider(
    session: Session,
    config: Configuration,
    candidat: Candidate,
    conversation_id: uuid.UUID,
    confirmation_id: uuid.UUID,
    accepte: bool,
) -> AgentConfirmation | None:
    """La décision explicite du candidat. None si la confirmation n'est pas à lui (404)."""
    attente = session.scalar(
        select(AgentConfirmation)
        .where(
            AgentConfirmation.id == confirmation_id,
            AgentConfirmation.conversation_id == conversation_id,
        )
        .with_for_update()  # deux clics simultanés : un seul passe
    )
    if attente is None:
        return None
    if attente.status != "en_attente":
        raise ConfirmationImpossible("Cette demande a déjà été traitée.")
    maintenant = datetime.now(UTC)
    if attente.expires_at <= maintenant:
        _clore(attente, "expiree", maintenant)
        session.commit()
        raise ConfirmationImpossible("Cette demande a expiré : redemandez-la dans le chat.")
    if not accepte:
        _clore(attente, "annulee", maintenant)
        if attente.tool == "reserver_entretien":  # la liste montrée n'est plus à jour
            demarches.effacer(session, conversation_id)
        session.commit()
        return attente
    # Les droits sont vérifiés à nouveau au moment d'écrire, pas seulement à la demande.
    if not candidat.user_id or not config.utilisable(attente.tool):
        raise ConfirmationImpossible("Cette opération n'est plus autorisée.")
    # Marquée confirmée avant d'écrire : le service de préinscription valide sa propre
    # transaction, et un second clic simultané doit déjà trouver la demande traitée.
    attente.status, attente.decided_at = "confirmee", maintenant
    session.flush()
    _, appliquer = ECRITURES[attente.tool]
    dossier = attente.arguments  # la demande est effacée plus bas : trace et langue d'abord
    try:
        resultat = appliquer(session, candidat, dossier)
    except Exception:
        _echec(session, attente.id)
        raise
    attente.result = resultat
    if resultat["statut"] in ("ok", "brouillon"):  # la démarche est terminée
        demarches.effacer(session, conversation_id)
    session.add(
        AgentToolCall(
            conversation_id=conversation_id,
            tool=attente.tool,
            arguments=_champs(dossier),  # les noms des champs, jamais leurs valeurs
            arguments_hash=empreinte(dossier),
            outcome="ok" if resultat["statut"] == "ok" else resultat["statut"],
        )
    )
    _clore(attente, "confirmee", maintenant)  # après l'écriture : le dossier a été consommé
    session.commit()
    return attente
