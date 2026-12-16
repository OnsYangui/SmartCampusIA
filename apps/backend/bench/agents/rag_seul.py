"""SA-61 — Référence : le RAG actuel de develop seul, sans agent (option --source reelle).

Toute question part dans `services/answering.answer` : c'est ce que fait le chat aujourd'hui.
"""

from bench.agents.outils import Contexte, executer


def repondre(llm, ctx: Contexte, question: str, callbacks: list) -> str:
    resultat = executer(ctx, "rechercher_documents", {"question": question})
    return resultat.get("reponse") or resultat.get("message") or ""
