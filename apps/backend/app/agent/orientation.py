"""SA-66 — Parcours d'orientation personnalisée de l'agent du chat.

1. Les informations demandées au candidat : son diplôme, son niveau, le domaine qui l'intéresse
   et ses objectifs (la moyenne du bac est facultative, elle affine la vérification).
2. Le profil se complète au fil de la conversation (`conversations.orientation_profile`) ; tant
   qu'il manque une information, l'agent pose UNE question, la suivante dans l'ordre.
3. Le profil est comparé aux prérequis publiés de chaque formation (SA-21 :
   `catalog.assess_eligibility`), au niveau d'entrée, au domaine et aux objectifs.
4. Chaque recommandation est expliquée (raisons, points à vérifier, source officielle) ; les
   formations écartées le sont avec leur motif. L'avis reste indicatif : l'établissement décide.
"""

import re
import uuid
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy.orm import Session

from app.agent.outils import mots, normalise, proches
from app.models import Conversation, Program
from app.services import catalog
from app.services.catalog import ProgramFilters
from app.services.intent import subject_of

CHAMPS = ("diplome", "niveau", "domaine", "objectifs")  # ordre des questions
FACULTATIFS = ("moyenne",)

QUESTIONS = {
    "fr": {
        "diplome": "Pour vous orienter, quel est votre baccalauréat (sa section) ou votre "
        "dernier diplôme ?",
        "niveau": "Où en êtes-vous : en terminale, bac obtenu, bac+2 (prépa, BTS…) ou bac+3 ?",
        "domaine": "Quel domaine vous intéresse (informatique, gestion, génie civil…) ?",
        "objectifs": "Quel est votre objectif : devenir ingénieur, un diplôme en 3 ans pour "
        "travailler vite, poursuivre en master… ?",
    },
    "en": {
        "diplome": "To guide you, which baccalaureate (bac section) or last diploma do you hold?",
        "niveau": "Where are you now: final year, bac obtained, bac+2 or bac+3?",
        "domaine": "Which field interests you (computer science, management, civil engineering…)?",
        "objectifs": "What is your goal: become an engineer, a 3-year degree to start working "
        "soon, go on to a master's…?",
    },
    "ar": {
        "diplome": "لتوجيهك، ما هي شعبة الباكالوريا أو آخر شهادة تحصلت عليها؟",
        "niveau": "ما هو مستواك: سنة رابعة ثانوي، باكالوريا، باك+2 أو باك+3؟",
        "domaine": "ما هو المجال الذي يهمك (إعلامية، تصرف، هندسة مدنية...)؟",
        "objectifs": "ما هو هدفك: أن تصبح مهندسا، شهادة في 3 سنوات للعمل بسرعة، "
        "مواصلة الماجستير...؟",
    },
}

# Sections du bac tunisien, avec les façons courantes de les écrire.
SECTIONS = {
    "Mathématiques": r"\bmaths?\b|mathemati|رياضيات",
    "Sciences expérimentales": r"sc(?:iences?)?\.? ?exp|experimental|علوم تجريبية",
    "Sciences techniques": r"techni|تقنية",
    "Sciences de l'informatique": r"informati|\binfo\b|إعلامية",
    "Économie et gestion": r"eco(?:nomie)?\b|gestion|اقتصاد|تصرف",
    "Lettres": r"lettres|آداب",
    "Sport": r"\bsport|رياضة",
}
NIVEAUX = {  # niveau -> types de formations accessibles à l'entrée
    "bac": {"prepa", "licence"},
    "bac+2": {"ingenieur", "licence"},
    "bac+3": {"ingenieur", "mastere"},
    "bac+5": {"mastere"},
}
OBJECTIFS = {  # mots de l'objectif -> types de formations qui y mènent
    "ingenieur": (r"ingenieur|engineer|مهندس", {"prepa", "ingenieur"}),
    "court": (r"3 ans|trois ans|travailler|vite|rapide|court|licence|job|work", {"licence"}),
    "master": (r"master|recherche|research|ماجستير", {"mastere", "licence"}),
}
POUR_OBJECTIF = {  # pourquoi la formation sert l'objectif du candidat
    "prepa": "Elle prépare à l'entrée en cycle ingénieur, en accord avec votre objectif.",
    "licence": "Elle mène à une licence en {duree} ans, en accord avec votre objectif.",
    "ingenieur": "Elle mène au diplôme d'ingénieur, en accord avec votre objectif.",
    "mastere": "Elle mène à un mastère, en accord avec votre objectif.",
}
PREREQUIS_MAX = 300  # caractères repris des prérequis publiés (la source donne le texte entier)


def question(champ: str, langue: str) -> str:
    """La question suivante, dans la langue du candidat (derja : arabe ; arabizi : français)."""
    cle = {"derja": "ar", "arabizi": "fr"}.get(langue, langue)
    return QUESTIONS.get(cle, QUESTIONS["fr"])[champ]


def section_bac(diplome: str | None) -> str | None:
    texte = normalise(diplome or "")
    if not texte:
        return None
    return next((nom for nom, motif in SECTIONS.items() if re.search(motif, texte)), None)


def niveau_de(texte: str | None) -> str | None:
    """« terminale », « bac obtenu », « 2e année prépa », « licence » -> bac, bac+2, bac+3…"""
    t = normalise(texte or "")
    if not t:
        return None
    if m := re.search(r"bac ?\+ ?(\d)", t):
        n = int(m.group(1))
        return "bac+5" if n >= 5 else "bac+3" if n >= 3 else "bac+2" if n >= 2 else "bac"
    if re.search(r"master|mastere|ingenieur diplome|bac\+5", t):
        return "bac+5"
    if re.search(r"licence|bachelor|3e annee|3eme annee|اجازة|إجازة", t):
        return "bac+3"
    if re.search(r"prepa|preparatoire|bts|dut|2e annee|2eme annee|iset", t):
        return "bac+2"
    if re.search(r"bac|terminale|4e annee|lycee|باك|بكالوريا", t):
        return "bac"
    return None


def _moyenne(valeur: Any) -> Decimal | None:
    try:
        moyenne = Decimal(str(valeur).replace(",", "."))
    except (InvalidOperation, ValueError):
        return None
    return moyenne if 0 <= moyenne <= 20 else None


def fusionner(session: Session, conversation_id: uuid.UUID, nouveau: dict[str, Any]) -> dict:
    """Ajoute au profil gardé dans la conversation ce que le candidat vient de dire."""
    conversation = session.get_one(Conversation, conversation_id)
    profil = dict(conversation.orientation_profile or {})
    for champ in (*CHAMPS, *FACULTATIFS):
        valeur = nouveau.get(champ)
        if valeur not in (None, ""):
            profil[champ] = str(valeur).strip()[:200]
    if deduit := niveau_de(profil.get("diplome")):
        profil["niveau"] = deduit  # le diplôme dit le niveau : « bac maths » est le niveau bac
    conversation.orientation_profile = profil
    session.commit()
    return profil


def manquant(profil: dict[str, Any]) -> str | None:
    return next((c for c in CHAMPS if not profil.get(c)), None)


def _raisons(
    session: Session, p: Program, profil: dict, section: str | None, moyenne: Decimal | None
):
    """(retenue, raisons, points à vérifier, motif d'exclusion, source) pour une formation."""
    niveau = niveau_de(profil["niveau"]) or "bac"
    if p.type not in NIVEAUX.get(niveau, set()):
        return None
    conditions = catalog.published_requirements(p, date.today())
    raisons, verifier = [], []
    domaine = mots(profil["domaine"]) | mots(subject_of(profil["domaine"]) or "")
    if proches(domaine, mots(f"{p.name} {p.field or ''}")):
        raisons.append(f"Elle correspond au domaine qui vous intéresse ({profil['domaine']}).")
    elif suites := [
        suite.name
        for suite, _ in catalog.list_pathways(session, p.id)
        if proches(domaine, mots(f"{suite.name} {suite.field or ''}"))
    ]:
        raisons.append(f"Elle donne accès à « {suites[0]} », dans le domaine qui vous intéresse.")
    else:
        return None  # hors du domaine demandé : ni recommandée, ni écartée
    if conditions is None:
        verifier.append("Les conditions d'admission ne sont pas encore publiées.")
        return True, raisons, verifier, None, None
    if niveau == "bac":
        avis = catalog.assess_eligibility(conditions, section, moyenne)
        if avis.status == "not_eligible":
            motif = (
                f"La section {section} n'est pas dans les sections publiées."
                if any(c.criterion == "bac_section" and not c.met for c in avis.checks)
                else f"La moyenne minimale publiée est {conditions.min_bac_average}."
            )
            return False, raisons, verifier, motif, conditions.source_url
        for c in avis.checks:
            if c.criterion == "bac_section":
                raisons.append(f"Votre bac {section} fait partie des sections acceptées.")
            if c.criterion == "min_bac_average":
                raisons.append(
                    f"Votre moyenne ({moyenne}) atteint le minimum publié "
                    f"({conditions.min_bac_average})."
                )
        if "bac_section" in avis.unverified and not conditions.bac_sections:
            verifier.append("Les sections acceptées ne sont pas précisées.")
        if "min_bac_average" in avis.unverified and conditions.min_bac_average is not None:
            verifier.append(f"Moyenne minimale publiée : {conditions.min_bac_average}.")
    if conditions.prerequisites:
        diplome = mots(profil["diplome"])
        if niveau != "bac" and proches(diplome, mots(conditions.prerequisites)) >= 2:
            raisons.append("Votre diplôme figure dans les prérequis publiés.")
        texte = conditions.prerequisites
        if len(texte) > PREREQUIS_MAX:
            texte = texte[:PREREQUIS_MAX].rsplit(" ", 1)[0] + "…"
        verifier.append(f"Prérequis publiés : {texte}")
    return True, raisons, verifier, None, conditions.source_url


def orienter(session: Session, arguments: dict[str, Any]) -> dict[str, Any]:
    """Recommandations expliquées pour un profil complet ; sinon la question suivante."""
    profil = {k: v for k, v in arguments.items() if v not in (None, "")}
    if champ := manquant(profil):
        return {"statut": "profil_incomplet", "manquant": champ, "profil": profil}
    section = section_bac(profil["diplome"])
    moyenne = _moyenne(profil.get("moyenne"))
    objectif = normalise(profil["objectifs"])
    vises = set().union(*(t for motif, t in OBJECTIFS.values() if re.search(motif, objectif)))
    retenues, ecartees = [], []
    for p in catalog.list_programs(session, ProgramFilters(), 0, 500)[0]:
        analyse = _raisons(session, p, profil, section, moyenne)
        if analyse is None:
            continue
        ok, raisons, verifier, motif, source = analyse
        if not ok:
            ecartees.append({"code": p.code, "nom": p.name, "motif": motif, "source": source})
            continue
        if p.type in vises:
            raisons.append(POUR_OBJECTIF[p.type].format(duree=p.duration_years))
        score = len(raisons) + (2 if p.type in vises else 0)
        retenues.append(
            (
                score,
                {
                    "code": p.code,
                    "nom": p.name,
                    "etablissement": p.institution.code,
                    "type": p.type,
                    "duree_annees": p.duration_years,
                    "raisons": raisons,
                    "a_verifier": verifier,
                    "source": source,
                },
            )
        )
    retenues.sort(key=lambda r: -r[0])  # tri stable : l'ordre du catalogue départage
    return {
        "statut": "ok",
        "profil": profil,
        "recommandations": [r for _, r in retenues[:3]],
        "ecartees": ecartees,
        "avertissement": "Avis indicatif : la décision d'admission revient à l'établissement.",
    }
