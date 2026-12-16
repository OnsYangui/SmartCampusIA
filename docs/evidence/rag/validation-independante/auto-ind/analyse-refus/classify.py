"""Joins saved B0 traces (confirmed benchmark outcome) with the pre-LLM replay (confirmed stage content). Read-only."""
import collections
import json
from pathlib import Path

H = Path(__file__).resolve().parent
tr = {r["id"]: r for r in json.loads((H / "refus-B0-traces.json").read_text("utf-8"))}
rp = {r["id"]: r for r in json.loads((H / "replay-pre-llm.json").read_text("utf-8"))}
ids = list(tr)
# 1. is the replay faithful to the benchmark? intent path / retrieval executed / no-retrieval agree with benchmark mode
agree = sum((tr[i]["mode"] == "none") == (not rp[i]["retrieval_ran"]) for i in ids)
print(f"fidélité du rejeu : mode recherche/sans recherche identique au benchmark sur {agree}/{len(ids)}")
ref = [i for i in ids if tr[i]["status"] != "answered"]
ok = [i for i in ids if tr[i]["status"] == "answered"]


def cause(i):
    t, p = tr[i], rp[i]
    if t["status"] == "clarification":
        return "C0 clarification demandée sans recherche"
    if t["guard"] in ("unsupported_claim", "unsupported_term", "off_question", "off_topic"):
        return f"C5 réponse générée puis rejetée par un contrôle ({t['guard']})"
    s = p["stage"]
    if not p["retrieval_ran"]:
        return "C? aucune recherche au rejeu"
    if not s["raw"]["gold_in"]:
        return "C1 page attendue non récupérée"
    if not s["rel"]["gold_in"]:
        return "C3a page attendue retirée par relevant()"
    if not s["pref"]["gold_in"]:
        return "C3b page attendue retirée par preferred()"
    if not s["evid"]["gold_in"]:
        return "C3c page attendue retirée par select_evidence() (similarité < 0,30, injection, budget)"
    if not s["evid"]["span_in"]:
        return "C4 page attendue dans le contexte mais phrase-preuve absente (contexte insuffisant : fragment non retenu)"
    return "C6 phrase-preuve dans le contexte, le générateur refuse (refus malgré preuve suffisante)"


for lab, grp in (("REFUSÉES (93)", ref), ("RÉPONDUES (227), témoin", ok)):
    c = collections.Counter(cause(i) if lab.startswith("REF") else ("réponse " + ("avec phrase-preuve dans le contexte" if rp[i]["retrieval_ran"] and rp[i]["stage"]["evid"] and rp[i]["stage"]["evid"]["span_in"] else "sans phrase-preuve dans le contexte" if rp[i]["retrieval_ran"] else "sans recherche")) for i in grp)
    print("\n" + lab)
    for k, v in sorted(c.items()):
        ex = [i for i in grp if (cause(i) if lab.startswith("REF") else None) == k][:5] if lab.startswith("REF") else []
        print(f"  {v:3d}  {k}" + (f"   ex: {ex}" if ex else ""))
print("\nREFUSÉES : similarité du meilleur passage attendu (si récupéré) :")
sims = [min(x for x in rp[i]["stage"]["raw"]["gold_sims"] if x is not None) if rp[i]["retrieval_ran"] and rp[i]["stage"]["raw"]["gold_sims"] and any(x is not None for x in rp[i]["stage"]["raw"]["gold_sims"]) else None for i in ref]
print("  sims connues", sum(s is not None for s in sims), "| < 0,30 :", sum(s is not None and s < 0.30 for s in sims), "| 0,30-0,45 :", sum(s is not None and 0.30 <= s < 0.45 for s in sims), "| >= 0,45 :", sum(s is not None and s >= 0.45 for s in sims))
print("intent des refusées :", collections.Counter(rp[i]["intent"] for i in ref).most_common(8))
print("intent des répondues :", collections.Counter(rp[i]["intent"] for i in ok).most_common(8))
print("phrase-preuve dans le contexte final (réponse attendue possible) : refusées", sum(rp[i]["retrieval_ran"] and rp[i]["stage"]["evid"]["span_in"] for i in ref if rp[i]["retrieval_ran"]), "/", len(ref), "| répondues", sum(rp[i]["retrieval_ran"] and rp[i]["stage"]["evid"]["span_in"] for i in ok), "/", len(ok))
json.dump({i: cause(i) for i in ref}, open(H / "causes-refus.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
