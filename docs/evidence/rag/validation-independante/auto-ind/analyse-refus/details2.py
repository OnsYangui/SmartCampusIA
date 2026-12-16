"""Third pass, read-only (DB read-only): why gold pages are cut at select_evidence (C3c) and why the span is missing from a retrieved gold page (C4)."""
import json
import re
import sys
import unicodedata
from pathlib import Path

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H.parents[5] / "apps" / "backend"))
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from app.core.config import get_settings  # noqa: E402

norm = lambda s: re.sub(r"[^a-z0-9]+", "", unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode())  # noqa: E731
tr = {r["id"]: r for r in json.loads((H / "refus-B0-traces.json").read_text("utf-8"))}
ca = json.loads((H / "causes-refus.json").read_text("utf-8"))
ev = {}
for d in "AB":
    for x in (H.parent / f"AUTO-IND-{d}.jsonl").open(encoding="utf-8"):
        r = json.loads(x)
        ev[r["id"]] = r
print("C3c : rang (par document distinct) de la page attendue dans la recherche brute ; MAX_PASSAGES=5, budget 6000 caractères")
for i in [k for k, v in ca.items() if v.startswith("C3c")]:
    docs = tr[i]["ranked"]
    print(" ", i, "rang page attendue =", min(docs.index(g) + 1 for g in tr[i]["gold"] if g in docs), "sur", len(docs))
u = make_url(get_settings().database_url)
eng = create_engine(u.set(database=f"{u.database}_demo"), connect_args={"options": "-c default_transaction_read_only=on"})
print("\nC4 : la phrase-preuve est-elle dans un AUTRE fragment de la page attendue ?")
with eng.connect() as c:
    for i in [k for k, v in ca.items() if v.startswith("C4")]:
        span = norm(ev[i]["evidence"])
        n = tot = 0
        for g in tr[i]["gold"]:
            url = "https://" + g.replace("__", "/") + "/"
            rows = c.execute(text("select f.content from document_fragments f join documents d on d.id=f.document_id where d.source_uri in (:a,:b) and d.source_type='web_page'"), {"a": url, "b": url.rstrip("/")}).all()
            tot += len(rows)
            n += sum(span in norm(r[0]) for r in rows)
        print(" ", i, "fragments de la page :", tot, "| contenant la phrase-preuve :", n)
