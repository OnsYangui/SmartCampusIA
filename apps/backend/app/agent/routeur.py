"""SA-62 — Sélection et appel des outils : le Router LangGraph choisi en SA-61, dans le chat.

Graphe fixe (docs/architecture-agentique.md) :
    router ──> outils ──> rediger
       └─────> documents (le RAG existant, SA-54/55, avec ses citations vérifiées)

- `router` : UN appel au modèle, sortie JSON imposée (schéma `Route`) : l'outil qui répond au
  besoin du candidat, un second outil si la question en pose deux (cas mixte M1 du banc), et
  les arguments écrits dans sa demande. Le modèle ne voit que les outils autorisés (SA-67).
- `outils` : le Backend exécute, toujours à travers `securite` (permissions, limites,
  confirmation avant écriture, SA-63).
- `rediger` : la réponse est écrite par le Backend à partir des données (`reponses.py`), avec
  leurs sources ; le RAG garde sa propre rédaction vérifiée. Le modèle n'écrit jamais un fait
  du catalogue lui-même.
Salutations, remerciements et tentatives d'injection sont traités comme avant, sans le routeur.
SA-76 : pendant une démarche (préinscription, rendez-vous), la réponse du candidat à la question
posée va directement à l'outil, sans le modèle ; « annuler » l'arrête ; une autre question est
traitée normalement, puis l'agent rappelle la question en attente.
"""

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any, Literal, TypedDict

import httpx
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.agent import (
    configuration,
    demarches,
    demarches_textes,
    orientation,
    preinscription,
    rendezvous,
    reponses,
    securite,
)
from app.agent.outils import (
    LECTURES_PAR_FORMATION,
    OUTILS,
    preciser_formation,
    repli_documents,
    trouver_formation,
)
from app.core.config import Settings
from app.models import Candidate, Conversation
from app.schemas.chat import ChatTurn
from app.services.answering import SMALL_TALK, Citation, Emit, GroundedAnswer, answer, language_of
from app.services.chat import LLMResponseError, LLMTimeoutError, LLMUnavailableError
from app.services.guards import is_injection
from app.services.indexing import Embedder
from app.services.intent import institutions_in, intent_of
from app.services.llm_gate import gate
from app.services.memory import form_answer_placeholder

logger = logging.getLogger(__name__)

# SA-76 : les démarches menées pas à pas, et qui sait lire la réponse à leur question.
DEMARCHES = {"preinscrire": preinscription, "reserver_entretien": rendezvous}


def a_conserver(conversation: Conversation, texte: str) -> str:
    """Ce que l'historique garde du message du candidat.

    Tant qu'une question de la préinscription est posée, tout message du candidat est remplacé
    par une trace sans valeur, qu'il soit compris ou non, long, avec un « ? » ou des chiffres :
    on ne devine pas ce qui est personnel. Le texte reçu reste lu tel quel par l'agent pour ce
    tour ; la valeur n'est gardée que dans la démarche en cours, puis dans le dossier confirmé.
    Gardés tels quels : « annuler », le choix de la formation, la demande initiale (avant la
    démarche) et tout message hors démarche.
    """
    demarche = conversation.agent_procedure
    if not demarche or demarche.get("outil") != "preinscrire" or demarches.veut_annuler(texte):
        return texte
    champ = (demarches.correction(texte) or (demarche.get("champ"),))[0]
    if champ is None or champ == "program_id":  # la formation choisie n'est pas un renseignement
        return texte
    return form_answer_placeholder(demarches.LIBELLES[champ][0])


DOCUMENTS = "rechercher_documents"
AUCUN = "aucun"
Code = Literal[
    "rechercher_formations",
    "conditions_admission",
    "frais_formation",
    "orienter_candidat",
    "rechercher_documents",
    "preinscrire",
    "reserver_entretien",
    "aucun",
]


class Route(BaseModel):
    """Ce que le modèle doit rendre : le choix de l'outil et les arguments lus dans la demande."""

    outil: Code = Field(description="l'outil qui répond à la demande, ou aucun si hors sujet")
    second_outil: Code = Field(
        description="l'outil de la 2e question si la demande en pose deux, sinon aucun"
    )
    formation: str | None = None
    etablissement: str | None = None
    type: str | None = None
    mot_cle: str | None = None
    diplome: str | None = None
    niveau: str | None = None
    domaine: str | None = None
    objectifs: str | None = None
    moyenne: float | None = None
    creneau: str | None = None
    question_documents: str | None = Field(
        default=None,
        description="si deux outils : la partie de la demande pour rechercher_documents, recopiée",
    )


REGLES = """Règles :
- Le bac exigé ou les conditions pour entrer dans une formation précise : conditions_admission,
  même si le candidat écrit « je veux entrer en ... ».
- Les frais, le prix, le coût d'une formation : frais_formation.
- La liste des formations, « quelles licences proposez-vous » : rechercher_formations.
- orienter_candidat seulement si le candidat ne sait pas quoi choisir ou décrit son profil
  (bac, niveau, domaine, objectif) pour qu'on lui propose des formations.
- Le déroulement de l'entretien, les procédures, le paiement, les dates, les bourses
  (المنح الدراسية), les stages, la mobilité internationale, la vie de l'établissement :
  rechercher_documents.
- « Inscris-moi », « je veux me préinscrire en ... », « je choisis ... » : preinscrire.
- Prendre ou réserver un rendez-vous d'entretien, les créneaux disponibles :
  reserver_entretien (argument creneau si le candidat en cite un, par exemple « vendredi 14h »).
  Le déroulement de l'entretien reste rechercher_documents.
- second_outil : seulement si la demande pose deux questions reliées par « et » qui relèvent
  de deux outils différents. Exemple : « Quelles sont les conditions d'admission en licence et
  comment se passe l'entretien ? » donne outil = conditions_admission, formation = « licence »,
  second_outil = rechercher_documents et question_documents = « comment se passe
  l'entretien ? ». Pour une seule question, second_outil = aucun.
- Une question qui suit la conversation (« et les frais ? ») reprend la formation dont on parlait.
Remplis seulement les arguments de l'outil choisi, avec des valeurs écrites par le candidat.
N'invente aucune valeur : laisse vide ce qui n'est pas dit."""


def prompt_routeur(config: configuration.Configuration) -> str:
    """Le modèle ne voit que les outils que le responsable autorise (SA-67)."""
    visibles = [o for o in OUTILS.values() if config.utilisable(o.code)]
    liste = "\n".join(f"- {o.code} : {o.description}" for o in visibles)
    return (
        "Tu classes la demande d'un candidat de SmartCampus (IIT, ISB). Choisis l'outil parmi :\n"
        f"{liste}\n- aucun : la demande ne concerne ni les formations, ni l'admission.\n{REGLES}"
    )


def _contexte(question: str, historique: Sequence[ChatTurn]) -> str:
    """Les derniers échanges, pour comprendre « et les frais ? » ou une réponse à une question."""
    derniers = [f"{'Candidat' if t.role == 'user' else 'Assistant'} : {t.content[:300]}"
                for t in historique[-4:]]  # fmt: skip
    if not derniers:
        return question
    return "Conversation récente :\n" + "\n".join(derniers) + f"\n\nDemande : {question}"


async def choisir(settings: Settings, systeme: str, demande: str) -> Route:
    """Un appel au modèle, sortie JSON imposée par le schéma de `Route`."""
    corps = {
        "model": settings.ollama_model,
        "stream": False,
        "think": False,
        "format": Route.model_json_schema(),
        "keep_alive": settings.ollama_keep_alive,
        "messages": [{"role": "system", "content": systeme}, {"role": "user", "content": demande}],
        "options": {
            "temperature": 0,
            "num_predict": 200,
            "num_ctx": settings.ollama_num_ctx,
        },
    }
    delai = httpx.Timeout(settings.ollama_timeout_seconds, connect=5.0)
    try:
        async with httpx.AsyncClient(base_url=settings.ollama_base_url, timeout=delai) as client:
            reponse = await client.post("/api/chat", json=corps)
            reponse.raise_for_status()
    except httpx.TimeoutException as exc:
        raise LLMTimeoutError from exc
    except httpx.HTTPError as exc:
        raise LLMUnavailableError from exc
    try:
        return Route.model_validate_json(reponse.json()["message"]["content"])
    except (ValueError, KeyError, TypeError, ValidationError) as exc:
        raise LLMResponseError from exc


@dataclass
class Tour:
    """La réponse d'un tour de chat, et ce que l'agent a fait pour l'écrire."""

    reponse: GroundedAnswer
    outils: list[str]
    confirmation: dict[str, Any] | None = None


class Etat(TypedDict, total=False):
    question: str
    direct: bool  # salutation, injection, phrase vide : le RAG répond seul, comme avant SA-62
    route: Route
    resultats: list[tuple[str, dict[str, Any]]]  # (outil, résultat), dans l'ordre
    documents: GroundedAnswer | None
    tour: Tour
    reponse: str | None  # SA-76 : le message répond à la question de la démarche en cours
    abandon: bool  # SA-76 : « annuler » pendant une démarche


def _question_en_cours(historique: Sequence[ChatTurn]) -> str | None:
    """Le champ du profil que l'assistant vient de demander (SA-66), s'il y en a un."""
    if not historique or historique[-1].role != "assistant":
        return None
    dernier = historique[-1].content.strip()
    for champs in orientation.QUESTIONS.values():
        for champ, texte in champs.items():
            if dernier == texte:
                return champ
    return None


def formation_citee(session: Session, question: str) -> str | None:
    """Le modèle a oublié la formation : on la lit dans la phrase, si elle y est nette."""
    resolution = trouver_formation(session, question)
    return resolution.formation.code if resolution.statut == "ok" and resolution.formation else None


_NOM_CITE = re.compile(r"«\s*([^»]{2,80}?)\s*»")


def formation_du_contexte(session: Session, historique: Sequence[ChatTurn]) -> str | None:
    """« Et les frais ? » : la formation dont on parlait, lue dans les derniers échanges.

    Le candidat la dit en toutes lettres ; l'assistant la cite entre « ». Seule une formation
    nette compte : deux formations possibles, ou aucune, et l'agent demande laquelle.
    """
    for tour in reversed(historique[-6:]):
        textes = [tour.content] if tour.role == "user" else _NOM_CITE.findall(tour.content)
        for texte in textes:
            resolution = trouver_formation(session, texte)
            if resolution.statut == "ok" and resolution.formation:
                return resolution.formation.code
    return None


def partie_documentaire(question: str, partie: str) -> str:
    """La partie documentaire d'une question mixte, avec l'établissement que le candidat a dit.

    Recopiée seule, elle perd « à l'IIT » et le RAG remonte les passages des autres
    établissements. Seuls les établissements écrits dans la question sont ajoutés.
    """
    manquants = [c for c in institutions_in(question) if c not in institutions_in(partie)]
    return f"{partie} ({', '.join(manquants)})" if manquants else partie


# « Et combien dure cette formation ? » : la durée d'une formation est dans le catalogue publié,
# pas dans les documents. Le modèle du routeur l'envoie parfois aux documents : une règle sûre la
# ramène au catalogue, si la phrase parle d'une formation (pas du stage ni de l'entretien).
_DUREE = re.compile(
    r"\b(dur[eé]e|dure[nt]?|durer|combien\s+d[’' ]?\s*ann[eé]es?|combien\s+de\s+temps"
    r"|combien\s+d[’']ans|how\s+long|duration|how\s+many\s+years|lasts?|9a?d+e?ch|chhal)\b"
    r"|مدة|كم\s+سنة|قداش",
    re.IGNORECASE,
)
_FORMATION = re.compile(
    r"formation|cycle|licence|pr[eé]pa|mast[eè]re?|ing[eé]nieur|programme?|cursus|fili[eè]re"
    r"|parcours|[ée]tudes|degree|course|study|التكوين|تكوين|الدراسة|الشهادة|الإجازة|الاختصاص",
    re.IGNORECASE,
)
_AUTRE_DUREE = re.compile(
    r"entretien|interview|stage|internship|bourse|scholarship|paiement|inscription|rendez"
    r"|d[ée]lai|مقابلة|تربص|منحة",
    re.IGNORECASE,
)


def veut_duree(question: str) -> bool:
    """La question demande la durée d'une formation."""
    return bool(
        _DUREE.search(question)
        and _FORMATION.search(question)
        and not _AUTRE_DUREE.search(question)
    )


def a_executer(route: Route) -> list[str]:
    """Au plus deux outils, dans l'ordre de la question, sans doublon ni « aucun »."""
    return list(dict.fromkeys(c for c in (route.outil, route.second_outil) if c != AUCUN))


def construire(
    session: Session,
    settings: Settings,
    embed: Embedder | None,
    candidat: Candidate,
    conversation_id: Any,
    historique: Sequence[ChatTurn],
    resume: str | None,
    emit: Emit | None,
):
    """Le graphe d'un tour de chat ; la configuration (SA-67) est lue une fois par question."""
    config = configuration.lire(session)
    acteur = securite.Acteur(candidat, conversation_id)
    demarche = demarches.lire(session, conversation_id)

    async def rag(question: str) -> GroundedAnswer:
        return await answer(session, settings, embed, question, historique, resume, emit)

    async def documents_autorises(question: str) -> str | None:
        return await run_in_threadpool(
            securite.autoriser, session, settings, config, acteur, DOCUMENTS, question
        )

    def abandonner(code: str) -> None:
        """« Annuler » : la démarche et sa demande en attente sont oubliées, rien n'est écrit."""
        demarches.effacer(session, conversation_id)
        securite.annuler_demandes(session, conversation_id, code)
        session.commit()

    async def router(etat: Etat) -> Etat:
        question = etat["question"]
        if is_injection(question):
            return {"direct": True, "route": Route(outil=AUCUN, second_outil=AUCUN)}
        # SA-76 : pendant une démarche, la réponse attendue ne passe pas par le modèle.
        if demarche and demarche.get("outil") in DEMARCHES:
            code = demarche["outil"]
            if demarches.veut_annuler(question):
                return {"direct": False, "route": Route(outil=code, second_outil=AUCUN),
                        "abandon": True}  # fmt: skip
            if await run_in_threadpool(DEMARCHES[code].comprend, session, demarche, question):
                route = Route(outil=code, second_outil=AUCUN)
                return {"direct": False, "route": route, "reponse": question}
        if intent_of(question) in (*SMALL_TALK, "unclear"):
            return {"direct": True, "route": Route(outil=AUCUN, second_outil=AUCUN)}
        if emit and gate.busy(settings):
            await emit("stage", {"name": "queued"})
        async with gate.slot(settings):
            try:
                route = await choisir(
                    settings, prompt_routeur(config), _contexte(question, historique)
                )
            except LLMResponseError:
                logger.warning("Choix d'outil illisible : la question va aux documents")
                route = Route(outil=DOCUMENTS, second_outil=AUCUN)
        # SA-66 : la réponse à une question du profil complète ce seul champ du profil ; le
        # modèle ne réécrit pas les autres avec ce qu'il croit lire dans la conversation.
        champ = _question_en_cours(historique)
        if champ and route.outil in (AUCUN, DOCUMENTS, "orienter_candidat"):
            valeur = getattr(route, champ) or question
            profil = dict.fromkeys((*orientation.CHAMPS, *orientation.FACULTATIFS))
            route = route.model_copy(
                update={
                    **profil,
                    "outil": "orienter_candidat",
                    "second_outil": AUCUN,
                    champ: valeur,
                    "moyenne": route.moyenne,
                }
            )
        if (
            not champ
            and route.second_outil == AUCUN
            and route.outil in (DOCUMENTS, AUCUN, "rechercher_formations")
            and veut_duree(question)
        ):
            route = route.model_copy(update={"outil": "rechercher_formations"})
        logger.info("Route : %s + %s", route.outil, route.second_outil)
        # Une réponse mal écrite à la question de la démarche : la démarche la redemande.
        if demarche and demarche.get("champ") and route.outil in (AUCUN, demarche["outil"]):
            route = Route(outil=demarche["outil"], second_outil=AUCUN)
            return {"direct": False, "route": route, "reponse": question}
        return {"direct": False, "route": route}

    def suite(etat: Etat) -> str:
        codes = a_executer(etat["route"])
        return "documents" if etat["direct"] or codes in ([], [DOCUMENTS]) else "outils"

    async def documents(etat: Etat) -> Etat:
        """Une question des documents, ou hors catalogue : le RAG répond, comme avant SA-62."""
        question = etat["question"]
        if etat["direct"]:
            return {"tour": Tour(await rag(question), [])}
        refus = await documents_autorises(question)
        if refus:
            partie = reponses.rediger(DOCUMENTS, {"statut": refus}, language_of(question), 0)
            reponse = GroundedAnswer("no_evidence", partie.texte, language=language_of(question))
            return {"tour": Tour(reponse, [DOCUMENTS])}
        return {"tour": Tour(await rag(question), [DOCUMENTS])}

    async def outils(etat: Etat) -> Etat:
        route, question = etat["route"], etat["question"]
        resultats: list[tuple[str, dict[str, Any]]] = []
        documentaire = None
        codes = a_executer(route)
        if etat.get("abandon"):
            await run_in_threadpool(abandonner, route.outil)
            return {"resultats": [(route.outil, {"statut": "abandon"})], "documents": None}
        # Question mixte (M1) : le RAG ne reçoit que sa partie, sinon il répond aussi à l'autre.
        partie = route.question_documents if len(codes) > 1 else None
        faits: dict[str, dict[str, Any]] = {}
        for code in codes:
            if code == DOCUMENTS:
                continue
            arguments = {cle: getattr(route, cle, None) for cle in OUTILS[code].arguments}
            if code in DEMARCHES:
                arguments |= {"reponse": etat.get("reponse"), "langue": language_of(question)}
            if code == "rechercher_formations" and not veut_duree(question):
                arguments["formation"] = None  # la liste des formations ne désigne aucune formation
            elif (
                "formation" in arguments and not arguments["formation"] and not etat.get("reponse")
            ):
                arguments["formation"] = await run_in_threadpool(formation_citee, session, question)
                if not arguments["formation"] and (
                    code in LECTURES_PAR_FORMATION or code == "rechercher_formations"
                ):
                    # Une lecture seulement : une écriture ne devine jamais la formation.
                    arguments["formation"] = await run_in_threadpool(
                        formation_du_contexte, session, historique
                    )
            elif code in LECTURES_PAR_FORMATION and arguments.get("formation"):
                arguments["formation"] = await run_in_threadpool(
                    preciser_formation, session, arguments["formation"], route.etablissement,
                    question,
                )  # fmt: skip
            faits[code] = await run_in_threadpool(
                securite.executer, session, settings, config, acteur, code, arguments
            )
        # Une formation que le catalogue ne connaît pas du tout : les documents officiels
        # peuvent répondre. Un seul appel, après les outils, par la même autorisation (SA-63).
        repli = None
        for code, resultat in faits.items():
            if await run_in_threadpool(repli_documents, session, code, resultat, question):
                repli = code
                break
        refus = None
        if DOCUMENTS in codes or repli:
            refus = await documents_autorises(question)
            if not refus:
                # Repli : toute la demande, comme posée ; sinon la partie du RAG.
                documentaire = await rag(question if repli else partie or question)
                if repli and partie and documentaire.status == "no_evidence":
                    # Question mixte : les passages de la demande entière ont servi la formation
                    # inconnue, pas l'autre question. Ses propres passages, mêmes gardes.
                    documentaire = await rag(partie_documentaire(question, partie))
        # Seule une question à un outil est remplacée par les documents : dans une question
        # mixte, le RAG peut ne répondre qu'à une partie, et l'avis du catalogue reste dit.
        seul = DOCUMENTS not in codes
        remplace = (
            repli if repli and seul and not refus and documentaire.status != "no_evidence" else None
        )
        for code in codes:
            if code == DOCUMENTS:
                resultats.append((DOCUMENTS, {"statut": refus or "ok", "repli": bool(repli)}))
            elif code == remplace:
                resultats.append((code, {"statut": "repli"}))
            else:
                resultats.append((code, faits[code]))
        if repli and DOCUMENTS not in codes and not refus:
            resultats.append((DOCUMENTS, {"statut": "ok", "repli": True}))
        return {"resultats": resultats, "documents": documentaire}

    def rediger(etat: Etat) -> Etat:
        """Assemble les parties ; les fiches du catalogue suivent les citations du RAG."""
        langue = language_of(etat["question"])
        rag_reponse = etat.get("documents")
        citations = list(rag_reponse.citations) if rag_reponse else []
        textes, statuts, confirmation = [], [], None
        for code, resultat in etat["resultats"]:
            if resultat.get("statut") == "repli":
                continue  # les documents ont répondu à la place du catalogue
            if code == DOCUMENTS and rag_reponse and resultat.get("repli"):
                if rag_reponse.status != "no_evidence":
                    textes.append(rag_reponse.message)
                    statuts.append(rag_reponse.status)
                continue  # pas de source non plus : le refus du catalogue suffit, une seule fois
            if code == DOCUMENTS and rag_reponse:
                textes.append(rag_reponse.message)
                statuts.append(rag_reponse.status)
                continue
            partie = reponses.rediger(code, resultat, langue, settings.agent_confirmation_minutes)
            texte = partie.texte
            for source in partie.sources:
                numero = len(citations) + 1
                citations.append(
                    Citation(
                        number=numero,
                        fragment_id=None,
                        document_id=None,
                        document_title=source.titre,
                        document_version=1,
                        page_number=None,
                        section_title=None,
                        source_url=source.url,
                    )
                )
                texte += f" [{numero}]"
            textes.append(texte)
            statuts.append(partie.statut)
            confirmation = confirmation or partie.confirmation
        statut = next((s for s in ("answered", "clarification") if s in statuts), "no_evidence")
        reponse = GroundedAnswer(
            statut,
            "\n\n".join(textes),
            citations=citations,
            passages=list(rag_reponse.passages) if rag_reponse else [],
            guard=rag_reponse.guard if rag_reponse else None,
            language=langue,
            retrieval_ms=rag_reponse.retrieval_ms if rag_reponse else 0,
            generation_ms=rag_reponse.generation_ms if rag_reponse else 0,
        )
        return {"tour": Tour(reponse, [c for c, _ in etat["resultats"]], confirmation)}

    graphe = StateGraph(Etat)
    graphe.add_node("router", router)
    graphe.add_node("documents", documents)
    graphe.add_node("outils", outils)
    graphe.add_node("rediger", rediger)
    graphe.add_edge(START, "router")
    graphe.add_conditional_edges("router", suite, ["documents", "outils"])
    graphe.add_edge("outils", "rediger")
    graphe.add_edge("documents", END)
    graphe.add_edge("rediger", END)
    return graphe.compile()


async def repondre(
    session: Session,
    settings: Settings,
    embed: Embedder | None,
    candidat: Candidate,
    conversation_id: Any,
    question: str,
    historique: Sequence[ChatTurn] = (),
    resume: str | None = None,
    emit: Emit | None = None,
) -> Tour:
    """Le tour complet de l'agent pour une question du candidat."""
    graphe = construire(
        session, settings, embed, candidat, conversation_id, historique, resume, emit
    )
    demarche = await run_in_threadpool(demarches.lire, session, conversation_id)
    etat = await graphe.ainvoke({"question": question})
    tour = etat["tour"]
    # SA-76 : une autre question pendant une démarche ; l'agent rappelle où il en était.
    rappel = demarches_textes.rappel(demarche, language_of(question)) if demarche else None
    if rappel and demarche and demarche.get("outil") not in tour.outils:
        tour.reponse = replace(tour.reponse, message=f"{tour.reponse.message}\n\n{rappel}")
    return tour
