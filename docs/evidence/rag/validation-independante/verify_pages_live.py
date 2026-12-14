"""Check the 16 pages against the LIVE official sites (read-only HTTP GET, polite, generic user agent).
Snapshots + SHA-256 are saved so the check is reproducible; nothing here is human approval.
    python verify_pages_live.py   ->  preuves-site-<date>/ , verification-site-en-direct.csv
"""
import csv
import datetime
import hashlib
import html as H
import re
import subprocess
import time
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / f"preuves-site-{datetime.date.today().isoformat()}"
LISTINGS = ["https://iit.tn/licences/", "https://iit.tn/filieres-ingenieur/", "https://iit.tn/masters/", "https://isb.tn/", "https://isb.tn/licences-program/"]
fold = lambda s: re.sub(r"[^a-z0-9 ]+", " ", unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode())  # noqa: E731
norm = lambda u: u.lower().replace("http://", "https://").split("#")[0].rstrip("/")  # noqa: E731
GEN = set("licence master mastere professionnel national nationale en de des du la le et ingenieur cycle".split())


def get(url: str):
    """curl with TLS verification ON (never -k). Python's own CA bundle rejects iit.tn's chain ('certificate has expired'); the OS store accepts it."""
    tmp = OUT / "_tmp.bin"
    r = subprocess.run(["curl", "-sS", "-L", "-m", "25", "-A", "academic-rag-evaluation/1.0 (read-only)", "-o", str(tmp), "-w", "%{http_code} %{url_effective}", url],
                       capture_output=True, text=True)
    code, _, final = (r.stdout.strip() or "0 ").partition(" ")
    body = tmp.read_bytes() if tmp.exists() else b""
    tmp.unlink(missing_ok=True)
    return int(code or 0), final or url, body


OUT.mkdir(exist_ok=True)
snap, hashes = {}, []


def fetch(url: str):
    if url not in snap:
        snap[url] = get(url)
        st, _, body = snap[url]
        name = re.sub(r"^https?://", "", url).strip("/").replace("/", "__") + ".html"
        if body:
            (OUT / name).write_bytes(body)
        hashes.append(f"{hashlib.sha256(body).hexdigest() if body else '-' * 64}  {name}  HTTP {st}")
        time.sleep(1.0)
    return snap[url]


links = {}
for u in LISTINGS:
    st, _, body = fetch(u)
    for href, lab in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', body.decode("utf-8", "replace"), re.S | re.I):
        links.setdefault(norm(H.unescape(href)), []).append(u)
form = {r["url"]: r["formation"] for r in csv.DictReader((HERE.parent / "comparison" / "mapping-final.csv").open(encoding="utf-8-sig"), delimiter=";")}
nodes = {r["noeud"]: r["nom"] for r in csv.DictReader((HERE.parent / "mapping" / "mapping-nodes.csv").open(encoding="utf-8-sig"), delimiter=";")}
out = []
for r in csv.DictReader((HERE / "revue-pages-probables.csv").open(encoding="utf-8-sig"), delimiter=";"):
    u = r["url_page"]
    st, final, body = fetch(u)
    s = body.decode("utf-8", "replace")
    t = re.search(r"<title[^>]*>(.*?)</title>", s, re.S | re.I)
    heads = [" ".join(H.unescape(re.sub(r"<[^>]+>", " ", h)).split()) for h in re.findall(r"<h[1-3][^>]*>(.*?)</h[1-3]>", s, re.S | re.I)][:12]
    pname = nodes.get(r["noeud_propose"]) or form.get(u, "")
    core = {w for w in fold(pname).split() if w not in GEN and len(w) > 2}
    htxt = set(fold(" ".join([H.unescape(t.group(1)) if t else "", *heads])).split())
    name_ok = bool(core) and len(core & htxt) / len(core) >= 0.5
    direct = links.get(norm(u), [])
    dup = links.get(norm(r["page_doublon_propose"]), []) if r["page_doublon_propose"] else []
    if st != 200:
        cls = "SOURCE_INDISPONIBLE"
    elif r["noeud_propose"] in ("", "(aucun)"):
        cls = "AMBIGU_NON_RESOLU"
    elif name_ok and (direct or dup):
        cls = "CONFIRME_PAR_SOURCE_OFFICIELLE"
    else:
        cls = "INCERTAIN"
    out.append({"url_page": u, "http": st, "redirige_vers": final if norm(final) != norm(u) else "", "titre": H.unescape(t.group(1)).strip()[:80] if t else "",
                "nom_programme_dans_titres": name_ok, "lie_depuis_listing_en_direct": "; ".join(direct) or "non",
                "doublon_lie_depuis_listing": ("; ".join(dup) or "non") if r["page_doublon_propose"] else "sans objet",
                "classement": cls, "approbation_humaine": "AUCUNE (évaluation sans relecteur humain)"})
(OUT / "SHA256.txt").write_text("\n".join(hashes) + "\n", encoding="utf-8")
with (HERE / "verification-site-en-direct.csv").open("w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0]), delimiter=";")
    w.writeheader()
    w.writerows(out)
from collections import Counter  # noqa: E402

print(Counter(o["classement"] for o in out), "| listings joints :", [(u, snap[u][0]) for u in LISTINGS])
for o in out:
    print(o["classement"][:30].ljust(30), str(o["http"]), o["url_page"].replace("https://", "")[:58].ljust(58), "| direct:", "oui" if o["lie_depuis_listing_en_direct"] != "non" else "non", "| doublon:", o["doublon_lie_depuis_listing"][:12])
