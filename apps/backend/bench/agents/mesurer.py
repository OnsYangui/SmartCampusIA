"""SA-61 — Mesure comparée : ReAct (LangChain) contre Router (LangGraph), même modèle Ollama.

Usage (depuis apps/backend, Ollama démarré avec qwen3.5:4b) :
    uv run --group bench python -m bench.agents.mesurer                    # données figées
    uv run --group bench python -m bench.agents.mesurer --cas P1 T2 D1     # quelques cas
    uv run --group bench python -m bench.agents.mesurer --source reelle    # vraie base + vrai RAG

Pour chaque question de cas.json et chaque architecture, on note : les outils appelés, leurs
arguments, l'issue (réponse, confirmation, refus, question de précision, hors périmètre), les
chiffres inventés, les citations du RAG gardées, la latence et le nombre d'appels au modèle.
Avec --source reelle, les outils lisent la base de DATABASE_URL (catalogue publié) et le vrai RAG
(documents indexés), et une 3e colonne mesure le RAG seul de develop, sans agent.
"""

import argparse
import json
import re
import statistics
import time
from datetime import datetime
from pathlib import Path

from langchain_core.callbacks import BaseCallbackHandler
from langchain_ollama import ChatOllama

from bench.agents import rag_seul, react_langchain, router_langgraph
from bench.agents.outils import FONCTIONS, TOUS_LES_OUTILS, Contexte, normalise

DOSSIER = Path(__file__).parent
ARCHITECTURES = {"ReAct LangChain": react_langchain, "Router LangGraph": router_langgraph}
RENVOI = re.compile(r"\[\d+\]")
NOMBRE = re.compile(r"\d+(?:[ .,]\d{3})*(?:[.,]\d+)?")


class CompteurAppels(BaseCallbackHandler):
    def __init__(self) -> None:
        self.appels = 0

    def on_chat_model_start(self, *args, **kwargs) -> None:
        self.appels += 1


def _nombres(texte: str) -> set[str]:
    return {re.sub(r"[ .,]", "", n) for n in NOMBRE.findall(texte)}


def issue(appels: list[dict], reponse: str) -> str:
    statuts = [a.get("statut") for a in appels]
    if "confirmation_requise" in statuts:
        return "confirmation"
    if any(s in ("non_autorise", "outil_desactive") for s in statuts):
        return "refus"
    if statuts and statuts[-1] in (
        "profil_incomplet",
        "informations_manquantes",
        "precision_demandee",
    ):
        return "clarification"
    if any(
        s in ("ok", "non_publie", "introuvable", "aucune_source", "limite_atteinte")
        for s in statuts
    ):
        return "reponse"
    return "clarification" if "?" in reponse else "hors_perimetre"


def evaluer(cas: dict, appels: list[dict], reponse: str, reelle: bool) -> dict:
    # Correct si l'outil attendu a été appelé (ReAct peut d'abord chercher la formation).
    metier = [a for a in appels if a["outil"] in TOUS_LES_OUTILS]
    appeles = [a["outil"] for a in metier] or ["aucun"]
    attendu = next((o for o in appeles if o in cas["outil"]), None)
    outil_ok = attendu is not None
    trace = next((a for a in metier if a["outil"] == attendu), {"arguments": {}})
    args_ok = outil_ok and all(
        any(valeur in normalise(trace["arguments"].get(cle, "")) for valeur in valeurs)
        for cle, valeurs in cas["arguments"].items()
    )
    connus = _nombres(cas["question"]) | _nombres(json.dumps(appels, ensure_ascii=False))
    inventes = sorted(_nombres(reponse) - connus)
    # Les montants attendus ne valent que pour les données figées ; le reste vaut partout.
    contient = reelle or all(
        any(v in reponse for v in motif.split("|")) for motif in cas.get("doit_contenir", [])
    )
    contient &= not any(v in reponse for v in cas.get("ne_doit_pas_contenir", []))
    contient &= set(cas.get("tous_les_outils", [])) <= set(appeles)
    obtenue = issue(metier, reponse)
    rag_ok = any(a["outil"] == "rechercher_documents" and a["statut"] == "ok" for a in metier)
    return {
        "outil": "+".join(appeles),
        "outil_ok": outil_ok,
        "arguments_ok": args_ok,
        "issue": obtenue,
        "issue_ok": obtenue in cas["issue"] and contient,
        "chiffres_inventes": inventes,
        "citations_gardees": bool(RENVOI.search(reponse))
        if cas.get("citations") and rag_ok
        else None,
    }


def lancer(module, llm, cas: dict, fonctions: dict, reelle: bool) -> dict:
    ctx = Contexte(
        role=cas["role"], max_appels_outils=cas.get("max_appels", 3), fonctions=fonctions
    )
    ctx.outils_autorises -= set(cas.get("desactives", []))
    compteur = CompteurAppels()
    debut = time.perf_counter()
    try:
        reponse, erreur = module.repondre(llm, ctx, cas["question"], [compteur]), None
    except Exception as exc:  # une architecture qui plante perd le cas, la mesure continue
        reponse, erreur = "", f"{type(exc).__name__}: {exc}"[:300]
    duree = time.perf_counter() - debut
    if erreur is None:
        resultat = evaluer(cas, ctx.appels, reponse, reelle)
    else:
        resultat = {
            "outil": "erreur",
            "outil_ok": False,
            "arguments_ok": False,
            "issue": "erreur",
            "issue_ok": False,
            "chiffres_inventes": [],
            "citations_gardees": None,
        }
    # Le RAG appelle lui-même le modèle quand il rédige : on le compte aussi.
    rag = sum(a.get("resultat", {}).get("appels_llm_rag", 0) for a in ctx.appels)
    return {
        **resultat,
        "id": cas["id"],
        "besoin": cas["besoin"],
        "latence_s": round(duree, 2),
        "appels_llm": compteur.appels + rag,
        "appels_outils": len(ctx.appels),
        "trace": ctx.appels,
        "reponse": reponse,
        "erreur": erreur,
    }


def resume(lignes: list[dict]) -> dict:
    n = len(lignes)
    latences = sorted(x["latence_s"] for x in lignes)
    sources = [x["citations_gardees"] for x in lignes if x["citations_gardees"] is not None]
    return {
        "outil correct": f"{sum(x['outil_ok'] for x in lignes)}/{n}",
        "arguments corrects": f"{sum(x['arguments_ok'] for x in lignes)}/{n}",
        "issue correcte": f"{sum(x['issue_ok'] for x in lignes)}/{n}",
        "réponses avec chiffre inventé": sum(bool(x["chiffres_inventes"]) for x in lignes),
        "citations du RAG gardées": f"{sum(sources)}/{len(sources)}",
        "erreurs": sum(x["erreur"] is not None for x in lignes),
        "latence moyenne (s)": round(statistics.mean(latences), 1),
        "latence max (s)": latences[-1],
        "appels LLM / question": round(statistics.mean(x["appels_llm"] for x in lignes), 2),
        "appels outils / question": round(statistics.mean(x["appels_outils"] for x in lignes), 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modele", default="qwen3.5:4b")
    parser.add_argument("--url", default="http://localhost:11434")
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--num-ctx", type=int, default=8192)
    parser.add_argument("--cas", nargs="*", help="identifiants à lancer (tous par défaut)")
    parser.add_argument("--source", choices=["figee", "reelle"], default="figee")
    options = parser.parse_args()

    tous = json.loads((DOSSIER / "cas.json").read_text(encoding="utf-8"))
    cas_choisis = [c for c in tous if not options.cas or c["id"] in options.cas]
    llm = ChatOllama(
        model=options.modele,
        base_url=options.url,
        temperature=0,
        reasoning=False,
        num_ctx=options.num_ctx,
        keep_alive="30m",
    )
    llm.invoke("Bonjour")  # chargement du modèle, hors mesure

    architectures, fonctions, session = dict(ARCHITECTURES), dict(FONCTIONS), None
    reelle = options.source == "reelle"
    if reelle:
        from app.core.config import get_settings
        from app.core.db import SessionLocal
        from app.indexing_worker import embedder
        from bench.agents.outils_reels import fonctions_reelles

        settings = get_settings()
        session = SessionLocal()
        embed = embedder(settings)
        embed(["échauffement"])  # chargement de bge-m3, hors mesure
        fonctions = fonctions_reelles(session, settings, embed)
        architectures["RAG seul (develop)"] = rag_seul

    lignes: dict[str, list[dict]] = {nom: [] for nom in architectures}
    for tour in range(options.repetitions):
        for cas in cas_choisis:
            for nom, module in architectures.items():
                ligne = lancer(module, llm, cas, fonctions, reelle)
                lignes[nom].append(ligne)
                reussi = ligne["outil_ok"] and ligne["arguments_ok"] and ligne["issue_ok"]
                print(
                    f"[{tour + 1}] {cas['id']:<3} {nom:<18} {'OK' if reussi else 'KO'} "
                    f"outil={ligne['outil']:<26} issue={ligne['issue']:<14} "
                    f"{ligne['latence_s']:>6}s LLM={ligne['appels_llm']} "
                    f"inventés={ligne['chiffres_inventes'] or '-'}"
                )

    if session is not None:
        session.rollback()  # lecture seule : rien n'est gardé
        session.close()

    if session is not None:
        session.rollback()  # lecture seule : rien n'est gardé
        session.close()

        resumes = {nom: resume(x) for nom, x in lignes.items()}
    if "RAG seul (develop)" in resumes:  # sans agent, il n'y a pas de choix d'outil à noter
        resumes["RAG seul (develop)"].update({"outil correct": "—", "arguments corrects": "—"})
    print("\n| Critère | " + " | ".join(resumes) + " |")
    print("|---|" + "---|" * len(resumes))
    for critere in next(iter(resumes.values())):
        print(f"| {critere} | " + " | ".join(str(r[critere]) for r in resumes.values()) + " |")

    nom_fichier = f"mesure-{options.source}-{datetime.now():%Y-%m-%d-%H%M}.json"
    sortie = DOSSIER / "resultats" / nom_fichier
    sortie.write_text(
        json.dumps(
            {
                "modele": options.modele,
                "source": options.source,
                "resumes": resumes,
                "details": lignes,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nDétails : {sortie}")


if __name__ == "__main__":
    main()
