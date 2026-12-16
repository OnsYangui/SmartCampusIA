"""Read-only: false refusals of B0 on AUTO-IND answerable questions, from the SAVED traces only (results/B0-{A,B}-r1.json).
Traces available per row: status, guard, mode, ranked (raw retrieval output of answering._retrieve), cited, answer text. NOT available:
similarity scores, passage text, output of relevant()/preferred()/select_evidence(), raw LLM output. Stages are therefore only
confirmed where a trace names them (guard, mode, rank of gold in `ranked`)."""
import collections
import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
rows = []
for d in "AB":
    for r in json.loads((HERE / "results" / f"B0-{d}-r1.json").read_text("utf-8"))["rows"]:
        r["draw"] = d
        rows.append(r)
ans = [r for r in rows if r["expect"] == "answer"]
dom = lambda g: g.split("__")[0]  # noqa: E731


def rank(r):
    return next((i for i, p in enumerate(r["ranked"], 1) if p in set(r["gold"])), 0)


def cls(r):
    if r["status"] == "answered":
        return "répondu"
    if r["status"] == "clarification":
        return "T0 clarification demandée (aucune recherche, mode=none)"
    if r["guard"] in ("unsupported_claim", "unsupported_term", "off_question", "off_topic", "unsupported_value"):
        return f"T1 réponse générée puis rejetée par un contrôle ({r['guard']})"
    k = rank(r)
    if k == 0:
        return "T2 page attendue absente de la recherche brute (sans garde)"
    return f"T3 page attendue dans la recherche brute (rang {'1-3' if k <= 3 else '4+'}), refus sans garde (étape non tracée)"


for r in ans:
    r["cls"] = cls(r)
ref = [r for r in ans if r["status"] != "answered"]
print("réponses attendues", len(ans), "| non répondues", len(ref), f"({len(ref) / len(ans):.1%})")
print("longueur de `ranked` :", collections.Counter(len(r["ranked"]) for r in ans).most_common(4))
c = collections.Counter(r["cls"] for r in ref)
for k, v in sorted(c.items()):
    ex = [r["id"] for r in ref if r["cls"] == k][:6]
    print(f"{v:3d}  {k}  ex: {ex}")
print("\nrang de la page attendue pour TOUTES les questions avec réponse, répondues vs non :")
for lab, grp in (("répondues", [r for r in ans if r["status"] == "answered"]), ("refusées", ref)):
    print(lab, dict(collections.Counter(("absent" if rank(r) == 0 else "1" if rank(r) == 1 else "2-3" if rank(r) <= 3 else "4+") for r in grp)))


def cut(name, key):
    g = collections.defaultdict(lambda: [0, 0])
    for r in ans:
        g[key(r)][0] += 1
        g[key(r)][1] += r["status"] != "answered"
    print(f"\npar {name} : " + " | ".join(f"{k} {v[1]}/{v[0]} ({v[1] / v[0]:.0%})" for k, v in sorted(g.items())))


cut("langue", lambda r: r["lang"])
cut("établissement (page attendue)", lambda r: dom(r["gold"][0]))
cut("suivi", lambda r: "suivi" if r["cat"] == "auto_followup" else "direct")
cut("tirage", lambda r: r["draw"])
cut("multi-pages", lambda r: "multi" if len(r["gold"]) > 1 else "une page")
print("\nmodes des refus :", collections.Counter((r["status"], r["mode"]) for r in ref))
print("garde sur refus :", collections.Counter(r["guard"] for r in ref))
print("réponses 'claims_removed' parmi les répondues :", sum(r["guard"] == "claims_removed" for r in ans if r["status"] == "answered"))
json.dump([{k: r[k] for k in ("id", "draw", "lang", "cat", "status", "guard", "mode", "gold", "ranked", "cls", "q")} for r in ans], open(HERE / "analyse-refus" / "refus-B0-traces.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
