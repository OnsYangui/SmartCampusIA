"""SA-61 — Prototype B : Router avec LangGraph.

Graphe fixe : `router` (1 appel au modèle, sortie JSON imposée : un outil et ses arguments)
→ `executer` (Backend : contrôles + outil) → `rediger`. La rédaction n'appelle le modèle que si
l'outil a renvoyé des données du catalogue ; les réponses du RAG (déjà vérifiées, avec citations),
les refus, confirmations et questions de précision sont transmis par le Backend sans nouvel appel.
"""

import json
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from bench.agents.outils import DESCRIPTIONS, Contexte, executer

Outil = Literal[
    "rechercher_documents",
    "rechercher_formations",
    "conditions_admission",
    "frais_formation",
    "orienter_candidat",
    "creneaux_entretien",
    "soumettre_preinscription",
    "reserver_entretien",
    "aucun",
]


class Route(BaseModel):
    outil: Outil = Field(description="l'outil qui répond à la demande, ou aucun si hors sujet")
    formation: str | None = None
    etablissement: str | None = None
    type: str | None = None
    mot_cle: str | None = None
    section_bac: str | None = None
    moyenne_bac: float | None = None
    interet: str | None = None
    nom: str | None = None
    email: str | None = None
    creneau_id: int | None = None


ARGUMENTS = {
    "rechercher_documents": [],  # le Backend transmet la question telle quelle au RAG
    "rechercher_formations": ["etablissement", "type", "mot_cle"],
    "conditions_admission": ["formation"],
    "frais_formation": ["formation"],
    "orienter_candidat": ["section_bac", "moyenne_bac", "interet"],
    "creneaux_entretien": [],
    "soumettre_preinscription": ["formation", "nom", "email"],
    "reserver_entretien": ["creneau_id"],
}
OUTILS_TEXTE = "\n".join(f"- {nom} : {texte}" for nom, texte in DESCRIPTIONS.items())
PROMPT_ROUTEUR = f"""Tu classes la demande d'un candidat de SmartCampus (IIT, ISB).
Choisis UN outil parmi :
{OUTILS_TEXTE}
- aucun : la demande ne concerne pas l'admission.
Remplis seulement les arguments de cet outil, avec des valeurs écrites dans la demande.
N'invente aucune valeur : laisse vide ce qui n'est pas dit."""
PROMPT_REDACTION = """Tu es l'assistant d'admission de SmartCampus. Réponds à la question en
3 phrases maximum, dans sa langue, en utilisant SEULEMENT les données JSON fournies. N'ajoute
aucun chiffre, condition ou formation absents des données."""

CHAMPS = {
    "section_bac": "la section de votre bac",
    "moyenne_bac": "votre moyenne au bac",
    "interet": "le domaine qui vous intéresse",
    "formation": "la formation visée",
    "nom": "votre nom complet",
    "email": "votre adresse e-mail",
}
MESSAGES = {
    "non_autorise": "Pour cette démarche, connectez-vous avec votre compte candidat.",
    "outil_desactive": "Cette information n'est pas disponible dans l'assistant pour le moment.",
    "limite_atteinte": "Je ne peux pas traiter davantage cette demande, reformulez-la plus "
    "simplement.",
    "outil_inconnu": "Je ne peux pas traiter cette demande.",
    "creneau_inconnu": "Ce créneau n'existe pas. Choisissez un créneau proposé.",
    "aucune_source": "Je n'ai pas trouvé cette information dans les documents officiels.",
}
HORS_SUJET = "Je réponds seulement aux questions sur les formations, l'admission et l'inscription."


class Etat(TypedDict, total=False):
    question: str
    route: Route
    resultat: dict
    reponse: str


def _message_backend(resultat: dict) -> str | None:
    """Les réponses que le Backend écrit lui-même, sans appeler le modèle."""
    statut = resultat.get("statut")
    if statut in ("aucune_source", "precision_demandee") and resultat.get("message"):
        return resultat["message"]  # le message du RAG lui-même
    if statut in MESSAGES:
        return MESSAGES[statut]
    if statut in ("profil_incomplet", "informations_manquantes"):
        manque = ", ".join(CHAMPS.get(m, m) for m in resultat["manquants"])
        return f"Pour continuer, pouvez-vous me donner : {manque} ?"
    if statut == "introuvable":
        return f"Je ne trouve pas la formation « {resultat.get('formation')} » dans le catalogue."
    if statut == "non_publie":
        return f"Cette information sur « {resultat['formation']} » n'est pas encore publiée."
    if statut == "ok" and "reponse" in resultat:
        return resultat["reponse"]  # réponse du RAG déjà vérifiée, citations comprises
    if statut == "confirmation_requise":
        recap = resultat["recapitulatif"]
        lignes = ", ".join(f"{k} : {v}" for k, v in recap.items() if k != "statut")
        return f"Récapitulatif ({lignes}). Cliquez sur « Confirmer » pour l'enregistrer."
    return None


def construire(llm, ctx: Contexte, callbacks: list):
    routeur = llm.with_structured_output(Route, method="json_schema")

    def router(etat: Etat) -> Etat:
        route = routeur.invoke(
            [("system", PROMPT_ROUTEUR), ("user", etat["question"])],
            config={"callbacks": callbacks},
        )
        return {"route": route}

    def executer_outil(etat: Etat) -> Etat:
        route = etat["route"]
        arguments = {cle: getattr(route, cle) for cle in ARGUMENTS[route.outil]}
        if route.outil == "rechercher_documents":
            arguments["question"] = etat["question"]
        return {"resultat": executer(ctx, route.outil, arguments)}

    def rediger(etat: Etat) -> Etat:
        if etat["route"].outil == "aucun":
            return {"reponse": HORS_SUJET}
        resultat = etat["resultat"]
        texte = _message_backend(resultat)
        if texte is None:
            donnees = json.dumps(resultat, ensure_ascii=False)
            reponse = llm.invoke(
                [
                    ("system", PROMPT_REDACTION),
                    ("user", f"Question : {etat['question']}\nDonnées : {donnees}"),
                ],
                config={"callbacks": callbacks},
            )
            texte = str(reponse.content)
        return {"reponse": texte}

    graphe = StateGraph(Etat)
    graphe.add_node("router", router)
    graphe.add_node("executer", executer_outil)
    graphe.add_node("rediger", rediger)
    graphe.add_edge(START, "router")
    graphe.add_conditional_edges(
        "router", lambda e: "rediger" if e["route"].outil == "aucun" else "executer"
    )
    graphe.add_edge("executer", "rediger")
    graphe.add_edge("rediger", END)
    return graphe.compile()


def repondre(llm, ctx: Contexte, question: str, callbacks: list) -> str:
    return construire(llm, ctx, callbacks).invoke({"question": question})["reponse"]
