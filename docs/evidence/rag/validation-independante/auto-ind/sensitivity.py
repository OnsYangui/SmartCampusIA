"""Prepares the sensitivity set: the B questions with equivalent facts (audit_cross.py) are LISTED, never removed from the dataset.
The metric-level sensitivity analysis (results without these ids) is applied at evaluation time; here only the exclusion list and the residual composition."""
import collections
import json

from common import HERE

R = json.load(open(HERE / "audit-croise-A-B.json", encoding="utf-8"))
ids = sorted({e[0] for e in R["faits_equivalents_meme_page (limite documentee)"]})
B = [json.loads(x) for x in (HERE / "AUTO-IND-B.jsonl").open(encoding="utf-8")]
rest = [b for b in B if b["id"] not in ids]
comp = lambda rows: {t: dict(collections.Counter(b["lang"] for b in rows if b["type"] == t)) for t in ("answerable", "unanswerable", "wrong_institution")}  # noqa: E731
out = {"regle": "liste d'exclusion pour analyse de sensibilité ; ces questions restent dans le jeu principal", "ids_exclus_B": ids, "n_exclus": len(ids),
       "B_complet": comp(B), "B_sans_les_exclus": comp(rest), "total_B_sans_exclus": len(rest)}
json.dump(out, open(HERE / "SENSIBILITE-exclusion-faits-equivalents.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("SENSIBILITE", len(ids), "exclus ;", json.dumps(out["B_sans_les_exclus"]["answerable"], ensure_ascii=False))
