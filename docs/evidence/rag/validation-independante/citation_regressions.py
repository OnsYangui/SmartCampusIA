"""Citation regressions of H+S arms against B0, from saved results only (no benchmark)."""
import json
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
from scripts.rag_eval.multilingual import slug  # noqa: E402

R = HERE.parent / "comparison" / "results"
load = lambda a: {r["id"]: r for r in json.loads((R / f"{a}.json").read_text("utf-8"))["rows"]}  # noqa: E731
u = make_url(get_settings().database_url)
with Session(create_engine(u.set(database=f"{u.database}_demo"), connect_args={"options": "-c default_transaction_read_only=on"})) as se:
    pub = {slug(x) for x in se.scalars(select(Document.source_uri).where(Document.source_type == "web_page", *student_visible()))}
B = load("B0-r1")
ok = lambda r: r["status"] == "answered" and bool(set(r["cited"]) & set(r["gold"]) & pub)  # noqa: E731
known = [q for q, r in B.items() if r["expect"] == "answer" and set(r["gold"]) & pub]
for a in ("HSA", "HSA-v2", "HSA-probable", "HSA-probable-v2"):
    X = load(a)
    lost = [q for q in known if ok(B[q]) and not ok(X[q])]
    won = [q for q in known if ok(X[q]) and not ok(B[q])]
    print(f"{a:16} cite l'attendue : {sum(ok(X[q]) for q in known)} (B0 {sum(ok(B[q]) for q in known)}) | regressions {len(lost)} {[(q, X[q]['status'], X[q]['mode']) for q in lost]} | gains {won}")
