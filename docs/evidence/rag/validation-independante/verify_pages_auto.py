"""AUTOMATED evidence for the 16 pages, from the saved official-site captures only (no network, no DB).
This is NOT human approval: it never writes to revue-pages-probables.csv. Output: verification-automatique-16-pages.csv
"""
import csv
import datetime
import html as H
import re
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE.parents[3] / "apps" / "backend" / "bench" / "results" / "corpus_v2" / "raw"
LISTINGS = ["iit.tn__licences.html", "iit.tn__filieres-ingenieur.html", "iit.tn__masters.html", "iit.tn__mastere.html", "isb.tn__isb.html", "isb.tn__licences-program.html"]
fold = lambda s: re.sub(r"[^a-z0-9 ]+", " ", unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode())  # noqa: E731
norm = lambda u: u.lower().replace("http://", "https://").split("#")[0].rstrip("/")  # noqa: E731
GEN = set("licence master mastere professionnel national nationale en de des du la le et ingenieur cycle".split())


def cap(url: str) -> Path:
    return RAW / (re.sub(r"^https?://", "", url).strip("/").replace("/", "__") + ".html")


def text_of(p: Path):
    s = p.read_text("utf-8", errors="replace")
    title = re.search(r"<title[^>]*>(.*?)</title>", s, re.S | re.I)
    heads = [re.sub(r"<[^>]+>", " ", h) for h in re.findall(r"<h[1-3][^>]*>(.*?)</h[1-3]>", s, re.S | re.I)]
    return H.unescape(title.group(1) if title else "").strip(), [" ".join(H.unescape(h).split()) for h in heads if h.strip()][:12], s


links = {}
for name in LISTINGS:
    p = RAW / name
    if p.exists():
        s = p.read_text("utf-8", errors="replace")
        for href, label in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', s, re.S | re.I):
            lab = " ".join(H.unescape(re.sub(r"<[^>]+>", " ", label)).split())
            if lab:
                links.setdefault(norm(H.unescape(href)), []).append((name, lab))
nodes = {r["noeud"]: r for r in csv.DictReader((HERE.parent / "mapping" / "mapping-nodes.csv").open(encoding="utf-8-sig"), delimiter=";")}
form = {r["url"]: r["formation"] for r in csv.DictReader((HERE.parent / "comparison" / "mapping-final.csv").open(encoding="utf-8-sig"), delimiter=";")}
out = []
for r in csv.DictReader((HERE / "revue-pages-probables.csv").open(encoding="utf-8-sig"), delimiter=";"):
    u, node = r["url_page"], nodes.get(r["noeud_propose"], {})
    p = cap(u)
    title, heads, body = text_of(p) if p.exists() else ("", [], "")
    seen = links.get(norm(u), [])
    pname = node.get("nom") or form.get(u, "")
    seen_dup = links.get(norm(r["page_doublon_propose"]), []) if r["page_doublon_propose"] else []
    core = {w for w in fold(pname).split() if w not in GEN and len(w) > 2}
    htxt = set(fold(" ".join([title, *heads])).split())
    name_in_page = bool(core) and len(core & htxt) / len(core) >= 0.5
    lvl = {"licence": "licence" in fold(" ".join(heads) + title), "mastere": bool(re.search(r"master", fold(" ".join(heads) + title)))}
    lvl_ok = (node.get("niveau") == "licence" and lvl["licence"]) or (node.get("niveau") == "mastere" and lvl["mastere"]) if node else None
    if not r["noeud_propose"] or r["noeud_propose"] == "(aucun)":
        verdict = "NON_CONCLUANT (aucun programme proposé : page ambiguë)"
    elif name_in_page and (seen or seen_dup):
        verdict = "SUPPORTE (titre concordant + lien officiel" + ("" if seen else " vers la page doublon") + ")"
    elif name_in_page:
        verdict = "PARTIEL (titre concordant ; page absente des listings capturés)"
    elif seen or seen_dup:
        verdict = "PARTIEL (lien officiel ; titre non concordant)"
    else:
        verdict = "NON_CONCLUANT (ni lien ni titre concordant)"
    out.append({"url_page": u, "noeud_propose": r["noeud_propose"], "capture_presente": p.exists(),
                "date_capture": datetime.date.fromtimestamp(p.stat().st_mtime).isoformat() if p.exists() else "",
                "titre_page": title[:90], "titres_h1_h3": " | ".join(heads[:4])[:200],
                "lien_dans_listing_officiel": "; ".join(f"{n} «{l[:40]}»" for n, l in seen[:2]) or "non",
                "nom_programme_dans_titre": name_in_page, "niveau_concorde": lvl_ok, "doublon_propose_lie_dans_listing": ("oui" if seen_dup else "non") if r["page_doublon_propose"] else "sans objet", "verification_automatique": verdict,
                "approbation_humaine": "REQUISE : non donnée"})
with (HERE / "verification-automatique-16-pages.csv").open("w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0]), delimiter=";")
    w.writeheader()
    w.writerows(out)
from collections import Counter  # noqa: E402

print(Counter(o["verification_automatique"].split(" (")[0] for o in out))
for o in out:
    print(o["verification_automatique"][:22].ljust(22), o["url_page"].replace("https://", "")[:62].ljust(62), "| lien:", o["lien_dans_listing_officiel"][:50])
