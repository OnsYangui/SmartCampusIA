"""Second pass, read-only: replay fidelity on ranking, reasons for late removal, cross-cuts of causes by language / institution / follow-up."""
import collections
import json
from pathlib import Path

H = Path(__file__).resolve().parent
tr = {r["id"]: r for r in json.loads((H / "refus-B0-traces.json").read_text("utf-8"))}
rp = {r["id"]: r for r in json.loads((H / "replay-pre-llm.json").read_text("utf-8"))}
ca = json.loads((H / "causes-refus.json").read_text("utf-8"))
# fidelity on the raw top-1 and gold presence
same_gold = sum(rp[i]["stage"]["raw"]["gold_in"] == (any(g in tr[i]["ranked"] for g in tr[i]["gold"])) for i in tr if rp[i]["retrieval_ran"])
print("rejeu = benchmark pour « page attendue dans la recherche brute » :", same_gold, "/", sum(rp[i]["retrieval_ran"] for i in tr))
short = lambda c: c.split()[0]  # noqa: E731
print("\nC3c (retirées par select_evidence) : n passages bruts / évidence ; sims du passage attendu")
for i in [k for k, v in ca.items() if short(v) == "C3c"][:13]:
    s = rp[i]["stage"]
    print(" ", i, "raw", s["raw"]["n"], "pref", s["pref"]["n"], "evid", s["evid"]["n"], "sims attendu", s["raw"]["gold_sims"], "top", s["raw"]["top_sim"])
print("\nCauses par langue (refusées) :")
cut = collections.defaultdict(collections.Counter)
for i, c in ca.items():
    cut[tr[i]["lang"]][short(c)] += 1
for l, c in sorted(cut.items()):
    print(" ", l, dict(sorted(c.items())))
print("\nCauses par établissement de la page attendue :")
cut = collections.defaultdict(collections.Counter)
for i, c in ca.items():
    cut[tr[i]["gold"][0].split("__")[0]][short(c)] += 1
for l, c in sorted(cut.items()):
    print(" ", l, dict(sorted(c.items())))
print("\nCauses : suivi vs direct :")
cut = collections.defaultdict(collections.Counter)
for i, c in ca.items():
    cut["suivi" if tr[i]["cat"] == "auto_followup" else "direct"][short(c)] += 1
for l, c in sorted(cut.items()):
    print(" ", l, dict(sorted(c.items())))
print("\nC1 (non récupérée) : établissement de la 1re page récupérée vs attendue")
c1 = [i for i, v in ca.items() if short(v) == "C1"]
print("  1re page = autre établissement que l'attendu :", sum(tr[i]["ranked"] and tr[i]["ranked"][0].split("__")[0] != tr[i]["gold"][0].split("__")[0] for i in c1), "/", len(c1))
print("  1re page générique (a-propos, isb, pcp…) :", sum(bool(tr[i]["ranked"]) and tr[i]["ranked"][0].split("__", 1)[-1] in ("a-propos", "isb", "pcp", "international", "iit") for i in c1))
print("  nombre de passages bruts moyens :", sum(rp[i]["stage"]["raw"]["n"] for i in c1) / len(c1))
print("\nC6 exemples (phrase-preuve dans le contexte mais refus) :")
for i in [k for k, v in ca.items() if short(v) == "C6"][:5]:
    print(" ", i, tr[i]["lang"], "|", tr[i]["q"][:110])
# denominators for rates by cause group per language
tot = collections.Counter(r["lang"] for r in tr.values())
print("\ntotaux par langue :", dict(tot))
