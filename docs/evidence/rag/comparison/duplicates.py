"""Content comparison of duplicate / ambiguous pages. READ-ONLY (database read + saved HTML).

For each page to settle, finds the most similar page among the 32 matched canonical pages and prints
text similarity, shared numbers and the modification date written in the official HTML.

    python docs/evidence/rag/comparison/duplicates.py
"""

import csv
import difflib
import io
import json
import re
import subprocess
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
MAP = ROOT / "docs/evidence/rag/mapping/mapping-pages.csv"
RAW = ROOT / "apps/backend/bench/results/corpus_v2/raw"
OUT = Path(__file__).parent


def sql(q: str) -> list[dict]:
    cmd = ["docker", "exec", "-i", "smartcampus-db-1", "psql", "-U", "smartcampus", "-d", "smartcampus_demo",
           "-c", f"BEGIN READ ONLY; COPY ({q}) TO STDOUT WITH CSV HEADER; ROLLBACK;"]
    out = subprocess.run(cmd, capture_output=True, check=True, encoding="utf-8").stdout
    body = out.split("\n", 1)[1] if out.startswith("BEGIN") else out
    return [r for r in csv.DictReader(io.StringIO(body)) if r.get("uri")]


def fold(t: str) -> str:
    t = unicodedata.normalize("NFD", t.lower())
    return re.sub(r"[^a-z0-9 ]+", " ", "".join(c for c in t if unicodedata.category(c) != "Mn"))


def tokens(t: str) -> set[str]:
    return {w for w in fold(t).split() if len(w) > 2}


def numbers(t: str) -> set[str]:
    return set(re.findall(r"\d[\d  ,.]*\d|\d", t))


def modified(url: str) -> str:
    slug = re.sub(r"^https?://(www\.)?", "", url).strip("/").replace("/", "__")
    f = RAW / f"{slug}.html"
    if not f.exists():
        return "(html absent)"
    m = re.search(r'"dateModified":"([^"]+)"|article:modified_time" content="([^"]+)"', f.read_text("utf-8", errors="replace"))
    return (m.group(1) or m.group(2))[:10] if m else "(non indiqué)"


rows = list(csv.DictReader(MAP.open(encoding="utf-8-sig"), delimiter=";"))
texts = {r["uri"]: r["text"] for r in sql(
    "select d.source_uri uri, string_agg(f.content, E'\\n' order by f.position) \"text\" "
    "from documents d join document_fragments f on f.document_id=d.id and f.is_current "
    "where d.status='active' group by 1")}
import math
from collections import Counter

by_url = {r["url"]: r for r in rows}
docs_tokens = {u: tokens(t) for u, t in texts.items() if u in by_url}
df = Counter(w for ts in docs_tokens.values() for w in ts)
N = len(docs_tokens)
idf = {w: math.log(N / c) for w, c in df.items()}  # words found on every page weigh ~0


def vec(u: str) -> dict[str, float]:
    return {w: idf[w] for w in docs_tokens[u] if idf[w] > 0.3}


def cosine(x: dict[str, float], y: dict[str, float]) -> float:
    dot = sum(v * y.get(w, 0.0) for w, v in x.items())
    nx, ny = math.sqrt(sum(v * v for v in x.values())), math.sqrt(sum(v * v for v in y.values()))
    return dot / (nx * ny) if nx and ny else 0.0


canon_urls = {r["noeud"]: r["url"] for r in rows if r["statut"] == "apparie" and r["noeud"]}
todo = [r for r in rows if r["statut"] in ("doublon_probable", "ambigu")]
report = []
for r in todo:
    mine = vec(r["url"])
    scored = sorted(
        ((cosine(mine, vec(o["url"])), o) for o in rows if o["institution"] == r["institution"] and o["url"] != r["url"]
         and o["url"] in docs_tokens), key=lambda t: -t[0])
    target_url = canon_urls.get(r["noeud"])
    rank = next((i + 1 for i, (_, o) in enumerate(scored) if o["url"] == target_url), None)
    score = next((sc for sc, o in scored if o["url"] == target_url), None)
    top = scored[0]
    a_text, b_text = texts[r["url"]], texts.get(target_url or "", "")
    na, nb = numbers(a_text), numbers(b_text)
    report.append(dict(
        url=r["url"], statut_initial=r["statut"], cible_proposee=r["noeud"] or "(aucune)",
        cible_url=target_url or "", cosinus_cible=round(score, 3) if score is not None else "",
        rang_cible_parmi_pages_etablissement=rank or "", plus_proche_url=top[1]["url"],
        plus_proche_noeud=top[1]["noeud"] or top[1]["statut"], cosinus_plus_proche=round(top[0], 3),
        nombres_communs_avec_cible=len(na & nb) if target_url else "", nombres_seulement_ici=len(na - nb) if target_url else "",
        nombres_seulement_cible=len(nb - na) if target_url else "",
        modifie_ici=modified(r["url"]), modifie_cible=modified(target_url) if target_url else ""))
(OUT / "duplicates.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), "utf-8")
with (OUT / "duplicates.csv").open("w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(report[0]), delimiter=";")
    w.writeheader(); w.writerows(report)
for x in report:
    print(f"{x['statut_initial'][:5]} {x['url'].split('.tn/')[1][:46]:46} cible={x['cible_proposee'][:22]:22} "
          f"cos={x['cosinus_cible']!s:5} rang={x['rang_cible_parmi_pages_etablissement']!s:3} | 1er={x['plus_proche_noeud'][:22]:22} {x['cosinus_plus_proche']:.2f} | "
          f"{x['modifie_ici']} / {x['modifie_cible']}")
