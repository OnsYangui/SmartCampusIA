"""Stage 1: live snapshot of the public pages + text extraction + DB text (READ-ONLY) for presence checks.
Run from apps/backend with its venv:  .venv/Scripts/python.exe ../../docs/evidence/rag/validation-independante/auto-ind/snapshot.py
"""
import csv
import datetime
import json
import subprocess
import sys
import time
from collections import Counter

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from common import HERE, SNAP, VI, extract, sha256_file, sha256_text, slug  # noqa: E402

pages = [r for r in csv.DictReader((VI.parent / "mapping" / "mapping-pages.csv").open(encoding="utf-8-sig"), delimiter=";")]
SNAP.mkdir(exist_ok=True)
rows, shas = [], []
for r in pages:
    u = r["url"]
    f = SNAP / (slug(u) + ".html")
    p = subprocess.run(["curl", "-sS", "-L", "-m", "30", "-A", "academic-rag-evaluation/1.0 (read-only)", "-o", str(f), "-w", "%{http_code}", u], capture_output=True, text=True)
    code = int(p.stdout.strip() or 0)
    if code != 200 and f.exists():
        f.unlink()
    title, lines = extract(f.read_bytes()) if code == 200 and f.exists() else ("", [])
    rows.append({"url": u, "institution": r["institution"], "http": code, "title": title, "lines": lines,
                 "sha256_html": sha256_file(f) if code == 200 and f.exists() else ""})
    shas.append(f"{rows[-1]['sha256_html'] or '-' * 64}  {f.name}  HTTP {code}")
    time.sleep(0.8)
# site-wide boilerplate: a line present on >= 25 % of reachable pages is template, not content
ok = [x for x in rows if x["http"] == 200]
cnt = Counter(l for x in ok for l in set(x["lines"]))
boiler = {l for l, c in cnt.items() if c >= max(4, 0.25 * len(ok))}
for x in rows:
    x["lines"] = [l for l in x["lines"] if l not in boiler]
    x["text"] = "\n".join(x["lines"])
    x["sha256_text"] = sha256_text(x["text"])
    del x["lines"]
# DB text of the same pages (what the RAG actually indexes), read-only
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

sys.path.insert(0, str(HERE.parents[4] / "apps" / "backend"))
from app.core.config import get_settings  # noqa: E402

u = make_url(get_settings().database_url)
eng = create_engine(u.set(database=f"{u.database}_demo"), connect_args={"options": "-c default_transaction_read_only=on"})
with eng.connect() as c:
    db = {r[0]: r[1] for r in c.execute(text("""select d.source_uri, string_agg(f.content, ' ' order by f.position) from documents d
        join document_fragments f on f.document_id=d.id and f.is_current where d.source_type='web_page' and d.status='active' group by 1"""))}
for x in rows:
    x["db_text"] = db.get(x["url"], "")
    x["db_sha256"] = sha256_text(x["db_text"])
with (HERE / "pages.jsonl").open("w", encoding="utf-8") as f:
    for x in rows:
        f.write(json.dumps(x, ensure_ascii=False) + "\n")
(HERE / "SNAPSHOT-SHA256.txt").write_text("\n".join(shas) + f"\n# boilerplate lines removed: {len(boiler)} ; date {datetime.date.today()}\n", encoding="utf-8")
print(f"pages {len(rows)} ; HTTP 200 : {len(ok)} ; sans texte DB : {sum(1 for x in rows if not x['db_text'])} ; boilerplate {len(boiler)} ; "
      f"texte moyen {sum(len(x['text']) for x in ok)//max(1,len(ok))} car.")
