"""Per-question analysis of the v2 replay, from saved results only (no benchmark is run).

    cd apps/backend && .venv/Scripts/python.exe ../../docs/evidence/rag/comparison/analysis_v2.py
"""
import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "apps" / "backend"))
from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.models import Document  # noqa: E402
from app.models.documents import student_visible  # noqa: E402
from scripts.rag_eval.multilingual import retrieval_scores, slug  # noqa: E402
from scripts.rag_eval.retrieval_metrics import paired_bootstrap  # noqa: E402

load = lambda a: {r["id"]: r for r in json.loads((HERE / "results" / f"{a}.json").read_text("utf-8"))["rows"]}  # noqa: E731
B = load("B0-r1")
ARMS = {"strict v1": load("HSA"), "strict v2": load("HSA-v2"), "prob v1": load("HSA-probable"), "prob v2": load("HSA-probable-v2")}
u = make_url(get_settings().database_url)
with Session(create_engine(u.set(database=f"{u.database}_demo"), connect_args={"options": "-c default_transaction_read_only=on"})) as se:
    pub = {slug(x) for x in se.scalars(select(Document.source_uri).where(Document.source_type == "web_page", *student_visible()))}


def rank(r):
    g = set(r["gold"]) & pub
    return next((i for i, p in enumerate(r["ranked"], 1) if p in g), 0)


def mrr(r):
    g = set(r["gold"]) & pub
    return retrieval_scores(r["ranked"], g)["mrr"] if g else None


known = [q for q, r in B.items() if mrr(r) is not None]
motivating = {"d005", "d006", "d046", "d047", "h011", "h047", "h052"}  # failures that led to the v2 resolver
print("== rang de la page attendue (0 = absente), statut, mode")
for q in sorted(motivating):
    print(q, B[q]["q"][:46].ljust(46), "B0", rank(B[q]), B[q]["status"][:6], "|",
          " | ".join(f"{n} {rank(a[q])} {a[q]['status'][:6]} {a[q]['mode'][:9]}" for n, a in ARMS.items()))
print()
for a in ("strict v2", "prob v2"):
    for label, ids in (("toutes (96)", known), ("sans les 7 motivantes", [q for q in known if q not in motivating]),
                       ("dev80 seul (non circulaire)", [q for q in known if q[0] == "d"]), ("sondes seules (circulaire)", [q for q in known if q[0] == "h"])):
        m = paired_bootstrap([mrr(ARMS[a][q]) for q in ids], [mrr(B[q]) for q in ids])
        h = paired_bootstrap([float(0 < rank(ARMS[a][q]) <= 3) for q in ids], [float(0 < rank(B[q]) <= 3) for q in ids])
        print(f"{a:10} {label:30} n={len(ids):3} dMRR {m[0]:+.3f} [{m[1]:+.3f};{m[2]:+.3f}]  dHit@3 {h[0]:+.3f} [{h[1]:+.3f};{h[2]:+.3f}]")
for a in ("strict v2", "prob v2"):
    g = [(q, rank(B[q]), rank(ARMS[a][q])) for q in known if rank(ARMS[a][q]) and (not rank(B[q]) or rank(ARMS[a][q]) < rank(B[q]))]
    l = [(q, rank(B[q]), rank(ARMS[a][q])) for q in known if rank(B[q]) and (not rank(ARMS[a][q]) or rank(ARMS[a][q]) > rank(B[q]))]
    print(f"\n{a} contre B0 : {len(g)} gains {g}\n   {len(l)} pertes {l}")
d = [mrr(ARMS["prob v2"][q]) - mrr(B[q]) for q in known]
sd = statistics.pstdev(d)
print(f"\nécart-type des écarts appariés de MRR (prob v2) : {sd:.3f} ; questions avec réponse nécessaires pour un IC de ±0,02 : {(1.96 * sd / 0.02) ** 2:.0f} ; "
      f"pour détecter +0,03 à 80 % de puissance : {((1.96 + 0.84) * sd / 0.03) ** 2:.0f} (hypothèse : même effet et même variance)")
unreached = [q for q, r in ARMS["prob v2"].items() if r["mode"] == "none"]
print(f"questions qui n'appellent jamais la recherche (réponse structurée) : {len(unreached)}/140")
