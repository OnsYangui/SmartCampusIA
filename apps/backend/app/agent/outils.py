"""SA-65 — Outils de consultation des formations, branchés sur les API existantes du catalogue.

L'agent ne lit jamais la base lui-même : chaque outil appelle les mêmes services que l'API
publique du catalogue (`services/catalog.py`, SA-20, SA-21, SA-96). Il ne reçoit donc que les
formations publiées et valides aujourd'hui, et les conditions d'admission et les tarifs publiés,
chacun avec sa source officielle. Une information non publiée revient avec le statut
`non_publie` : l'agent le dit au lieu d'inventer.

Chaque outil est décrit une seule fois dans `OUTILS` : sa description (lue par le routeur), la
source dont il dépend et les rôles qui peuvent l'utiliser (contrôlés par le Backend, SA-63).
"""

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Program
from app.services import catalog
from app.services.catalog import ProgramFilters
from app.services.intent import institutions_in, subject_of
from app.services.knowledge import level_in

VISITEUR = "visiteur"  # visiteur anonyme du chat (cookie de session)
CANDIDAT = "candidat"  # candidat connecté à son compte
TOUS = frozenset({VISITEUR, CANDIDAT})

# Sources que le responsable peut autoriser ou couper (SA-67).
SOURCES = {
    "catalogue": "Catalogue publié : formations, conditions d'admission et tarifs.",
    "documents": "Documents officiels publiés et indexés (réponses avec citations).",
}


@dataclass(frozen=True)
class Outil:
    code: str
    nom: str  # libellé affiché au responsable (SA-67)
    description: str  # ce que le routeur lit pour choisir l'outil
    source: str | None  # source dont l'outil dépend ; None pour une opération
    roles: frozenset[str]
    arguments: tuple[str, ...] = ()
    ecriture: bool = False  # modifie des données : confirmation explicite obligatoire (SA-63)


OUTILS: dict[str, Outil] = {
    outil.code: outil
    for outil in (
        Outil(
            "rechercher_formations",
            "Rechercher des formations",
            "Liste les formations publiées. Filtres facultatifs : etablissement (IIT ou ISB), "
            "type (prepa, licence, ingenieur, mastere), mot_cle (domaine ou nom).",
            "catalogue",
            TOUS,
            ("etablissement", "type", "mot_cle", "formation"),
        ),
        Outil(
            "preinscrire",
            "Préinscription à une formation",
            "Mène la préinscription du candidat connecté : recueille ses informations une à "
            "une, puis lui fait confirmer le récapitulatif (argument formation si elle est "
            "citée). « Inscris-moi », « je veux me préinscrire en ... ».",
            None,
            frozenset({CANDIDAT}),
            ("formation", "reponse", "langue"),
            ecriture=True,
        ),
        Outil(
            "reserver_entretien",
            "Rendez-vous d'entretien",
            "Propose les créneaux d'entretien libres au candidat connecté et réserve celui "
            "qu'il choisit après confirmation (argument creneau s'il en cite un). « Je veux "
            "un rendez-vous », « quels créneaux sont disponibles ? ».",
            None,
            frozenset({CANDIDAT}),
            ("creneau", "reponse", "langue"),
            ecriture=True,
        ),
        Outil(
            "conditions_admission",
            "Conditions d'admission",
            "Conditions d'admission publiées d'une formation précise : sections du bac "
            "acceptées, moyenne minimale, prérequis (argument formation).",
            "catalogue",
            TOUS,
            ("formation",),
        ),
        Outil(
            "frais_formation",
            "Tarifs publiés",
            "Frais de scolarité publiés d'une formation précise (argument formation).",
            "catalogue",
            TOUS,
            ("formation",),
        ),
        Outil(
            "orienter_candidat",
            "Orientation personnalisée",
            "Recommande des formations adaptées au profil quand le candidat ne sait pas quoi "
            "choisir. Arguments : diplome (bac et section, ou dernier diplôme), niveau (bac, "
            "bac+2, bac+3…), domaine (ce qui l'intéresse), objectifs (ce qu'il vise), moyenne.",
            "catalogue",
            TOUS,
            ("diplome", "niveau", "domaine", "objectifs", "moyenne"),
        ),
        Outil(
            "rechercher_documents",
            "Documents officiels",
            "Cherche dans les documents officiels : procédures, déroulement de l'entretien, "
            "règles de paiement, vie de l'établissement, partenariats. Réponse sourcée.",
            "documents",
            TOUS,
        ),
    )
}

TYPES = {"prepa", "licence", "ingenieur", "mastere", "autre"}
_VIDES = (
    "les des une pour dans avec sur est quel quelle quels quelles formation formations "
    "programme cycle diplome national nationale the and degree"
)
MOTS_VIDES = frozenset(_VIDES.split())


def normalise(texte: Any) -> str:
    decompose = unicodedata.normalize("NFKD", str(texte).strip().casefold())
    return "".join(c for c in decompose if not unicodedata.combining(c))


def mots(texte: str) -> set[str]:
    return {m for m in re.findall(r"\w+", normalise(texte)) if len(m) > 2 and m not in MOTS_VIDES}


def _proche(m: str, n: str) -> bool:
    """« info » ou « informatik » valent « informatique » ; « gestion » ne vaut pas « genie »."""
    if m == n:
        return True
    if min(len(m), len(n)) >= 4 and (m.startswith(n) or n.startswith(m)):
        return True
    return len(m) >= 6 and len(n) >= 6 and m[:6] == n[:6]


def proches(cherches: set[str], nom: set[str]) -> int:
    """Nombre de mots cherchés qui se retrouvent dans le nom de la formation."""
    return sum(any(_proche(m, n) for n in nom) for m in cherches)


@dataclass(frozen=True)
class Resolution:
    statut: str  # ok, introuvable, ambigu
    formation: Program | None = None
    choix: tuple[Program, ...] = ()


def trouver_formation(session: Session, texte: str | None) -> Resolution:
    """La formation publiée que le candidat désigne, par code, par nom ou par ses mots.

    Plusieurs formations aussi proches l'une que l'autre : `ambigu`, avec la liste, pour que
    l'agent demande laquelle au lieu de choisir à la place du candidat.
    """
    if not texte or not texte.strip():
        return Resolution("introuvable")
    formations = catalog.list_programs(session, ProgramFilters(), 0, 500)[0]
    cle = normalise(texte)
    for p in formations:
        if cle in (normalise(p.code), normalise(p.name)):
            return Resolution("ok", p)
    sujet = subject_of(texte)
    cherches = mots(texte) | (mots(sujet) if sujet else set())
    niveau = level_in(texte)
    etablissements = set(institutions_in(texte))
    # L'établissement nommé ferme la porte aux autres : « gestion à l'IIT » ne devient pas la
    # licence de l'ISB. Un établissement sans formation publiée ne restreint rien.
    if any(p.institution.code in etablissements for p in formations):
        formations = [p for p in formations if p.institution.code in etablissements]

    def score(p: Program) -> int:
        points = proches(cherches, mots(f"{p.name} {p.field or ''}"))
        if niveau and p.type == niveau:
            points += 1
        return points

    notes = [(score(p), p) for p in formations]
    meilleur = max((n for n, _ in notes), default=0)
    if meilleur == 0:
        return Resolution("introuvable")
    tete = [p for n, p in notes if n == meilleur]
    if len(tete) == 1:
        return Resolution("ok", tete[0])
    return Resolution("ambigu", choix=tuple(tete[:5]))


def preciser_formation(
    session: Session, formation: str, etablissement: str | None, question: str
) -> str:
    """Le modèle a coupé le nom (« licence », « الإعلامية ») : la phrase entière le précise.

    Seule une formation `ambigu` est reprise : l'établissement, le niveau et le sujet de la
    phrase la départagent. Une formation `introuvable` ne l'est jamais par le reste de la
    phrase, et une ambiguïté qui reste est posée au candidat.
    """
    if trouver_formation(session, formation).statut != "ambigu":
        return formation
    precise = trouver_formation(session, f"{formation} {etablissement or ''} {question}")
    return precise.formation.code if precise.statut == "ok" and precise.formation else formation


def formation_non_publiee(session: Session, texte: str) -> bool:
    """Le texte nomme une formation que le catalogue garde hors publication (retirée, brouillon).

    Seuls les mots distinctifs de son nom, tous présents, ou son code comptent : « licence »
    seul ne désigne pas la licence retirée.
    """
    publiees = {p.id for p in catalog.list_programs(session, ProgramFilters(), 0, 500)[0]}
    cle, cherches = normalise(texte), mots(texte)
    for p in session.scalars(select(Program)):
        if p.id in publiees:
            continue
        nom = mots(p.name)
        if normalise(p.code) in cle or normalise(p.name) in cle:
            return True
        if nom and proches(cherches, nom) == len(nom):
            return True
    return False


# Les outils du catalogue dont une formation inconnue peut être cherchée dans les documents.
LECTURES_PAR_FORMATION = frozenset({"conditions_admission", "frais_formation"})


def repli_documents(session: Session, code: str, resultat: dict[str, Any], question: str) -> bool:
    """Vrai seulement si aucune formation, publiée ou non, ne correspond à la demande.

    `ambigu` demande laquelle ; `non_publie` est la décision du responsable du catalogue ; une
    formation retirée ou en brouillon reste hors publication : aucun de ces cas ne passe par
    les documents.
    """
    if code not in LECTURES_PAR_FORMATION or resultat.get("statut") != "introuvable":
        return False
    if not (resultat.get("formation") or "").strip():
        return False  # aucune formation nommée : ce n'est pas une formation inconnue
    return not formation_non_publiee(session, f"{resultat.get('formation') or ''} {question}")


def _resume(p: Program) -> dict[str, Any]:
    return {
        "code": p.code,
        "nom": p.name,
        "etablissement": p.institution.code,
        "type": p.type,
        "duree_annees": p.duration_years,
        "domaine": p.field,
    }


def non_resolue(resolution: Resolution, demande: str | None) -> dict[str, Any]:
    if resolution.statut == "ambigu":
        return {
            "statut": "ambigu",
            "formation": demande,
            "choix": [{"code": p.code, "nom": p.name} for p in resolution.choix],
        }
    return {"statut": "introuvable", "formation": demande}


def rechercher_formations(session: Session, arguments: dict[str, Any]) -> dict[str, Any]:
    if arguments.get("formation"):  # « combien dure cette formation ? » : la formation désignée
        resolution = trouver_formation(session, arguments["formation"])
        if resolution.formation is not None:
            return {"statut": "ok", "formations": [_resume(resolution.formation)], "precise": True}
        if resolution.statut == "ambigu":
            return non_resolue(resolution, arguments["formation"])
    etablissement = arguments.get("etablissement")
    type_ = normalise(arguments.get("type") or "") or None
    filtres = ProgramFilters(
        institution=etablissement,
        type=type_ if type_ in TYPES else None,
        q=arguments.get("mot_cle"),
    )
    formations = catalog.list_programs(session, filtres, 0, 20)[0]
    if not formations and filtres.q:  # « info » ou « génie logiciel » : mots plutôt que texte exact
        tous = catalog.list_programs(session, ProgramFilters(etablissement, filtres.type), 0, 200)
        cherches = mots(filtres.q) | mots(subject_of(filtres.q) or "")
        formations = [p for p in tous[0] if proches(cherches, mots(f"{p.name} {p.field or ''}"))]
    return {"statut": "ok", "formations": [_resume(p) for p in formations]}


def conditions_admission(session: Session, arguments: dict[str, Any]) -> dict[str, Any]:
    resolution = trouver_formation(session, arguments.get("formation"))
    if resolution.formation is None:
        return non_resolue(resolution, arguments.get("formation"))
    p = resolution.formation
    conditions = catalog.published_requirements(p, date.today())
    if conditions is None:
        return {"statut": "non_publie", "formation": p.name, "code": p.code}
    return {
        "statut": "ok",
        "formation": p.name,
        "code": p.code,
        "etablissement": p.institution.code,
        "sections_bac": conditions.bac_sections,
        "moyenne_min": str(conditions.min_bac_average) if conditions.min_bac_average else None,
        "prerequis": conditions.prerequisites,
        "source": conditions.source_url,
        "verifie_le": conditions.verified_on.isoformat() if conditions.verified_on else None,
    }


def _montant(valeur: Decimal) -> str:
    """5800.000 -> « 5800 », 5800.500 -> « 5800.5 » : le montant exact, sans notation 5.8E+3."""
    texte = format(valeur, "f")
    return texte.rstrip("0").rstrip(".") if "." in texte else texte


def frais_formation(session: Session, arguments: dict[str, Any]) -> dict[str, Any]:
    resolution = trouver_formation(session, arguments.get("formation"))
    if resolution.formation is None:
        return non_resolue(resolution, arguments.get("formation"))
    p = resolution.formation
    frais = catalog.list_published_fees(session, p.id, date.today())
    if not frais:
        return {"statut": "non_publie", "formation": p.name, "code": p.code}
    return {
        "statut": "ok",
        "formation": p.name,
        "code": p.code,
        "etablissement": p.institution.code,
        "frais": [
            {
                "libelle": f.label,
                "annee": f.academic_year,
                "montant": _montant(f.amount),
                "devise": f.currency,
                "modalites": f.payment_terms,
                "source": f.source_url,
            }
            for f in frais
        ],
    }


# Outils exécutés par une fonction synchrone ; `rechercher_documents` passe par le RAG (étape 6).
FONCTIONS: dict[str, Callable[[Session, dict[str, Any]], dict[str, Any]]] = {
    "rechercher_formations": rechercher_formations,
    "conditions_admission": conditions_admission,
    "frais_formation": frais_formation,
}
