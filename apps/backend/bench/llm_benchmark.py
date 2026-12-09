"""Comparer plusieurs modèles Ollama : latence, vitesse, qualité, mémoire.

Lancer depuis apps/backend :
    uv run python -m bench.llm_benchmark
"""

import argparse
import json
import re
import statistics
import time
import unicodedata
from datetime import datetime
from pathlib import Path

import httpx

from app.services.chat import SYSTEM_PROMPT  # le même prompt que l'application

DOSSIER = Path(__file__).resolve().parent
MODELES = [
    "qwen3.5:4b",
    "qwen3.5:9b",
    "gemma4:e4b",
    "ministral-3:8b",
    "llama3.1:8b",
    "aya-expanse:8b",
    "command-r7b-arabic:7b",
]


FIN_REFLEXION = "</ifm|think>"  # balise de fin de réflexion de Jais


def normaliser(texte):
    """Minuscules et sans accents."""
    texte = unicodedata.normalize("NFKD", texte.replace("’", "'").lower())
    return "".join(c for c in texte if not unicodedata.combining(c))


def verification_ok(reponse, v):
    texte = normaliser(reponse)
    if v["type"] == "any":
        return any(normaliser(m) in texte for m in v["words"])
    if v["type"] == "all":
        return all(normaliser(m) in texte for m in v["words"])
    if v["type"] == "regex":
        return re.search(v["pattern"], texte) is not None
    if v["type"] == "none_regex":
        return re.search(v["pattern"], texte) is None
    if v["type"] == "arabic_script":
        return len(re.findall(r"[؀-ۿ]", reponse)) >= 10
    raise ValueError(v["type"])


def percentile(valeurs, p):
    """p=50 : la médiane ; p=95 : le temps des cas lents."""
    if not valeurs:
        return None
    v = sorted(valeurs)
    rang = (len(v) - 1) * p / 100
    bas = int(rang)
    haut = min(bas + 1, len(v) - 1)
    return v[bas] + (v[haut] - v[bas]) * (rang - bas)


def poser_question(client, modele, question, contexte, think=False):
    """Envoie la question en streaming et chronomètre la réponse."""
    systeme = SYSTEM_PROMPT + "\n\nVerified official information:\n" + contexte
    corps = {
        "model": modele,
        "stream": True,
        "messages": [
            {"role": "system", "content": systeme},
            {"role": "user", "content": question},
        ],
        "options": {"temperature": 0.3},
    }
    if think is not None:
        corps["think"] = think
    debut = time.perf_counter()
    premier_mot = None  # 1er mot écrit (réflexion comprise)
    premier_mot_reponse = None  # 1er mot après la réflexion (modèles comme Jais)
    texte = ""
    fin = {}
    with client.stream("POST", "/api/chat", json=corps) as r:
        if r.status_code >= 400:
            r.read()
            if think is not None and "think" in r.text.lower():
                return poser_question(client, modele, question, contexte, think=None)
            raise RuntimeError(r.text)
        for ligne in r.iter_lines():
            if not ligne:
                continue
            bloc = json.loads(ligne)
            texte += bloc.get("message", {}).get("content", "")
            if premier_mot is None and texte.strip():
                premier_mot = time.perf_counter() - debut
            if (
                premier_mot_reponse is None
                and FIN_REFLEXION in texte
                and texte.split(FIN_REFLEXION)[-1].strip()
            ):
                premier_mot_reponse = time.perf_counter() - debut
            if bloc.get("done"):
                fin = bloc
    if FIN_REFLEXION in texte:
        # Jais écrit d'abord sa réflexion en anglais : on garde seulement la vraie réponse.
        texte = texte.split(FIN_REFLEXION)[-1]
        premier_mot = premier_mot_reponse
    tokens = fin.get("eval_count") or 0
    duree_gen = (fin.get("eval_duration") or 0) / 1e9
    return {
        "reponse": texte.strip(),
        "premier_mot": premier_mot,
        "total": time.perf_counter() - debut,
        "tokens_s": tokens / duree_gen if duree_gen else None,
        "chargement": (fin.get("load_duration") or 0) / 1e9,
    }


def memoire(client, modele):
    """Mémoire du modèle chargé (Go) et part sur la carte graphique (%)."""
    for m in client.get("/api/ps").json().get("models", []):
        if modele in (m.get("name"), m.get("model")) and m.get("size"):
            return m["size"] / 1e9, 100 * (m.get("size_vram") or 0) / m["size"]
    return None, None


def decharger(client, modele):
    client.post("/api/generate", json={"model": modele, "keep_alive": 0})


def f(x, chiffres=2, unite=""):
    return "n/a" if x is None else f"{x:.{chiffres}f}{unite}"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--models", nargs="+", default=MODELES)
    p.add_argument("--repeat", type=int, default=3)
    p.add_argument("--limit", type=int)
    p.add_argument("--base-url", default="http://localhost:11434")
    args = p.parse_args()

    questions = json.loads((DOSSIER / "questions.json").read_text("utf-8"))[: args.limit]
    contexte = (DOSSIER / "contexte_gi_2026.md").read_text("utf-8")
    client = httpx.Client(base_url=args.base_url, timeout=httpx.Timeout(180, connect=5))

    installes = set()
    for m in client.get("/api/tags").json().get("models", []):
        installes |= {m.get("name"), m.get("model")}
    manquants = [m for m in args.models if m not in installes]
    if manquants:
        print("Télécharge d'abord :", ", ".join(manquants))
        return

    lignes, reponses, mesures = [], ["# Réponses (note chaque réponse de 1 à 5)\n"], []
    for modele in args.models:
        print(f"\n=== {modele} ===")
        decharger(client, modele)
        chauffe = poser_question(client, modele, "Bonjour", contexte)
        ram, gpu = memoire(client, modele)
        res = []
        for rep in range(1, args.repeat + 1):
            for q in questions:
                try:
                    r = poser_question(client, modele, q["question"], contexte)
                    ok = [verification_ok(r["reponse"], v) for v in q["checks"]]
                    r["qualite"] = sum(ok) / len(ok)
                except Exception as e:  # noqa: BLE001
                    r = {"erreur": str(e)}
                r.update(modele=modele, question=q["id"], passage=rep)
                res.append(r)
                mesures.append(r)
                etat = r.get("erreur") or f"{f(r['total'], 1)} s, qualité {r['qualite']:.0%}"
                print(f"  [{rep}/{args.repeat}] {q['id']:22} {etat}")
                if rep == 1:
                    texte = r.get("reponse") or "ERREUR : " + r.get("erreur", "")
                    reponses.append(f"\n## {q['id']} | {modele} | Note : __/5\n\n{texte}\n")
        decharger(client, modele)

        bons = [r for r in res if "erreur" not in r]
        pm = [r["premier_mot"] for r in bons if r["premier_mot"] is not None]
        tt = [r["total"] for r in bons]
        vit = [r["tokens_s"] for r in bons if r["tokens_s"]]
        qual = [r["qualite"] for r in bons]
        lignes.append(
            f"| {modele} | {f(percentile(pm, 50), 2, ' s')} | {f(percentile(pm, 95), 2, ' s')} "
            f"| {f(percentile(tt, 50), 1, ' s')} | {f(percentile(tt, 95), 1, ' s')} "
            f"| {f(statistics.mean(vit) if vit else None, 1)} "
            f"| {f(100 * statistics.mean(qual) if qual else None, 0, ' %')} "
            f"| {f(chauffe['chargement'], 1, ' s')} | {f(ram, 1, ' Go')} | {f(gpu, 0, ' %')} "
            f"| {len(res) - len(bons)}/{len(res)} |"
        )

    tableau = (
        "| Modèle | 1er mot p50 | 1er mot p95 | Total p50 | Total p95 | Tokens/s | Qualité "
        "| Chargement | Mémoire | GPU | Erreurs |\n" + "|---" * 11 + "|\n" + "\n".join(lignes)
    )
    sortie = DOSSIER / "results" / datetime.now().strftime("%Y-%m-%d_%H-%M")
    sortie.mkdir(parents=True, exist_ok=True)
    (sortie / "resume.md").write_text(tableau + "\n", "utf-8")
    (sortie / "reponses.md").write_text("".join(reponses), "utf-8")
    (sortie / "mesures.json").write_text(json.dumps(mesures, ensure_ascii=False, indent=1), "utf-8")
    print("\n" + tableau + f"\n\nRésultats enregistrés dans : {sortie}")


if __name__ == "__main__":
    main()