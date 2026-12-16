"""SA-61 — Prototype A : agent ReAct avec LangChain (create_agent).

Le modèle voit la liste des outils et décide lui-même, à chaque tour, d'appeler un outil ou de
répondre (boucle raisonnement → action → observation). Le Backend garde les contrôles dans
`outils.executer` (rôle, outils activés, limite d'appels, confirmation avant écriture).
"""

import json

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from bench.agents.outils import DESCRIPTIONS, Contexte, executer

PROMPT = """Tu es l'assistant d'admission de SmartCampus (IIT et ISB).
Règles :
- Pour toute information sur les formations, l'admission, les frais, l'orientation, les créneaux,
  la préinscription ou la réservation, appelle l'outil adapté. Pour les procédures, l'entretien,
  les règles de paiement, la vie de l'établissement ou les partenariats, appelle
  rechercher_documents. N'invente jamais un chiffre, une condition ou une formation : utilise
  seulement ce que renvoient les outils.
- rechercher_documents renvoie une réponse avec des renvois [1], [2] : garde-les tels quels.
- statut "non_publie", "introuvable" ou "aucune_source" : dis que l'information n'est pas publiée,
  sans deviner.
- statut "profil_incomplet", "informations_manquantes" ou "precision_demandee" : pose une
  question courte pour obtenir les éléments manquants.
- statut "confirmation_requise" : présente le récapitulatif et demande au candidat de cliquer sur
  « Confirmer ». Ne dis jamais que c'est enregistré.
- statut "non_autorise" : demande de se connecter avec un compte candidat.
- statut "outil_desactive" ou "limite_atteinte" : dis que tu ne peux pas répondre à cette partie.
- Hors sujet : dis poliment que tu réponds seulement aux questions d'admission.
Réponds en 3 phrases maximum, dans la langue de la question."""


class ArgsDocuments(BaseModel):
    question: str = Field(description="la question du candidat, reformulée si besoin")


class ArgsRecherche(BaseModel):
    etablissement: str | None = Field(None, description="IIT ou ISB")
    type: str | None = Field(None, description="prepa, licence ou ingenieur")
    mot_cle: str | None = None


class ArgsFormation(BaseModel):
    formation: str = Field(description="nom ou code de la formation")


class ArgsOrientation(BaseModel):
    section_bac: str | None = Field(None, description="section du baccalauréat")
    moyenne_bac: float | None = Field(None, description="moyenne du bac sur 20")
    interet: str | None = Field(None, description="domaine qui intéresse le candidat")


class ArgsPreinscription(BaseModel):
    formation: str | None = None
    nom: str | None = None
    email: str | None = None


class ArgsReservation(BaseModel):
    creneau_id: int | None = None


class ArgsVides(BaseModel):
    pass


SCHEMAS = {
    "rechercher_documents": ArgsDocuments,
    "rechercher_formations": ArgsRecherche,
    "conditions_admission": ArgsFormation,
    "frais_formation": ArgsFormation,
    "orienter_candidat": ArgsOrientation,
    "creneaux_entretien": ArgsVides,
    "soumettre_preinscription": ArgsPreinscription,
    "reserver_entretien": ArgsReservation,
}


def _outil(ctx: Contexte, nom: str) -> StructuredTool:
    def appeler(**arguments) -> str:
        return json.dumps(executer(ctx, nom, arguments), ensure_ascii=False)

    return StructuredTool.from_function(
        func=appeler, name=nom, description=DESCRIPTIONS[nom], args_schema=SCHEMAS[nom]
    )


def repondre(llm, ctx: Contexte, question: str, callbacks: list) -> str:
    # Le modèle voit tous les outils ; c'est le Backend qui refuse ceux qui sont désactivés.
    agent = create_agent(
        llm,
        tools=[_outil(ctx, nom) for nom in SCHEMAS],
        system_prompt=PROMPT,
        middleware=[ModelCallLimitMiddleware(run_limit=ctx.max_appels_outils + 2)],
    )
    etat = agent.invoke(
        {"messages": [{"role": "user", "content": question}]},
        config={"callbacks": callbacks, "recursion_limit": 20},
    )
    return str(etat["messages"][-1].content)
