"""SA-61 — Les mêmes outils branchés sur la vraie base et le vrai RAG (option --source reelle).

Lecture seule : catalogue publié via `services/catalog.py` (SA-20, SA-21, SA-96) et réponses
documentaires via `services/answering.answer` (RAG SA-54/55 : bge-m3, pgvector, citations
vérifiées). Les écritures (préinscription, réservation) restent simulées : rien n'est enregistré.
"""

import asyncio
from datetime import date

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Program
from app.services import catalog
from app.services.answering import answer
from app.services.catalog import ProgramFilters
from bench.agents.outils import FONCTIONS, INTERETS, normalise


def fonctions_reelles(session: Session, settings: Settings, embed) -> dict:
    def programmes() -> list[Program]:
        return catalog.list_programs(session, ProgramFilters(), 0, 200)[0]

    def resoudre(formation: str | None) -> Program | None:
        """Même règle que la version figée : code ou nom exact, sinon meilleur score unique."""
        if not formation:
            return None
        cle = normalise(formation)
        tous = programmes()
        for p in tous:
            if cle in (normalise(p.code), normalise(p.name)):
                return p
        mots = {m for m in cle.replace("'", " ").split() if len(m) > 2}
        scores = sorted(
            ((len(mots & set(normalise(p.name).split())), i) for i, p in enumerate(tous)),
            reverse=True,
        )
        if not scores or (len(scores) > 1 and scores[0][0] == scores[1][0]) or not scores[0][0]:
            return None
        return tous[scores[0][1]]

    def rechercher_formations(etablissement=None, type=None, mot_cle=None, **_) -> dict:
        filtres = ProgramFilters(institution=etablissement, type=type, q=mot_cle)
        trouvees = catalog.list_programs(session, filtres, 0, 50)[0]
        return {
            "statut": "ok",
            "formations": [
                {"code": p.code, "nom": p.name, "etablissement": p.institution.code}
                for p in trouvees
            ],
        }

    def conditions_admission(formation=None, **_) -> dict:
        p = resoudre(formation)
        if p is None:
            return {"statut": "introuvable", "formation": formation}
        conditions = catalog.published_requirements(p, date.today())
        if conditions is None:
            return {"statut": "non_publie", "formation": p.name}
        return {
            "statut": "ok",
            "formation": p.name,
            "sections_bac": conditions.bac_sections,
            "moyenne_min": str(conditions.min_bac_average) if conditions.min_bac_average else None,
            "prerequis": conditions.prerequisites,
            "source": conditions.source_url,
        }

    def frais_formation(formation=None, **_) -> dict:
        p = resoudre(formation)
        if p is None:
            return {"statut": "introuvable", "formation": formation}
        frais = catalog.list_published_fees(session, p.id, date.today())
        if not frais:
            return {"statut": "non_publie", "formation": p.name}
        return {
            "statut": "ok",
            "formation": p.name,
            "frais": [
                {
                    "libelle": f.label,
                    "annee": f.academic_year,
                    "montant": str(f.amount),
                    "devise": f.currency,
                }
                for f in frais
            ],
        }

    def orienter_candidat(section_bac=None, moyenne_bac=None, interet=None, **_) -> dict:
        manquants = [
            nom
            for nom, valeur in (
                ("section_bac", section_bac),
                ("moyenne_bac", moyenne_bac),
                ("interet", interet),
            )
            if valeur in (None, "")
        ]
        if manquants:
            return {"statut": "profil_incomplet", "manquants": manquants}
        mots = next((k for k in INTERETS if k in normalise(interet)), normalise(interet))
        proposees = []
        for p in programmes():
            texte = normalise(f"{p.name} {p.field or ''}")
            if not any(m[:5] in texte for m in str(mots).split()):
                continue
            avis = catalog.assess_eligibility(
                catalog.published_requirements(p, date.today()), section_bac, None
            )
            if avis.status != "not_eligible":
                proposees.append({"code": p.code, "nom": p.name, "avis": avis.status})
        return {"statut": "ok", "propositions": proposees[:3]}

    def rechercher_documents(question=None, **_) -> dict:
        # Le vrai pipeline RAG (avec son propre appel au modèle) : réponse + citations vérifiées.
        resultat = asyncio.run(answer(session, settings, embed, question or ""))
        if resultat.status == "clarification":  # le RAG demande une précision : on la garde
            return {"statut": "precision_demandee", "message": resultat.message}
        if resultat.status != "answered":
            return {"statut": "aucune_source", "message": resultat.message}
        return {
            "statut": "ok",
            "reponse": resultat.message,
            "sources": [c.document_title for c in resultat.citations],
            "appels_llm_rag": 1 if resultat.generation_ms else 0,
        }

    return {
        **FONCTIONS,  # créneaux, préinscription et réservation restent simulés
        "rechercher_formations": rechercher_formations,
        "conditions_admission": conditions_admission,
        "frais_formation": frais_formation,
        "orienter_candidat": orienter_candidat,
        "rechercher_documents": rechercher_documents,
    }
