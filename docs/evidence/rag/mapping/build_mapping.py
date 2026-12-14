"""Mapping of scraped official pages to a derived hierarchy. READ-ONLY.

Inputs : active documents of the preview database (read through `docker exec psql`, read-only
         transaction), the catalogue (4 programmes, their specialties), and the canonical nodes below.
Outputs: mapping-pages.csv, mapping-nodes.csv, summary.json (next to this script).
Writes nothing to the database. The canonical table comes from the OFFICIAL menus and listing pages
saved in `apps/backend/bench/results/corpus_v2/raw/` (see `evidence` column) and from the catalogue
`admission_source_url` values; nothing is inferred from names alone without a stated confidence.

    python docs/evidence/rag/mapping/build_mapping.py
"""

import csv
import io
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

OUT = Path(__file__).parent
IIT, ISB = "https://iit.tn/", "https://isb.tn/"
MENU_IIT = "menu iit.tn (iit.tn__licences.html)"
MENU_ISB = "menu isb.tn (isb.tn__isb.html)"
LIST_ISB = "listing https://isb.tn/licences-program/"

# node_id: (institution, level, kind, name, parent, canonical path, catalogue code, evidence)
N = {}


def node(i, nid, level, kind, name, parent, path, cat, ev):
    N[nid] = dict(inst=i, level=level, kind=kind, name=name, parent=parent, path=path,
                  catalogue=cat, evidence=ev)


# --- IIT -----------------------------------------------------------------------------------------
node("IIT", "IIT/prepa", "prepa", "programme", "Cycle préparatoire", "", "filieres-ingenieur/cycle-preparatoire/", "IIT-PREPA",
     "catalogue admission_source_url ; le menu pointe vers /prepa/ (page non publiée dans le corpus)")
node("IIT", "IIT/architecture", "inconnu", "programme", "Architecture", "", "architecture-2/", "", MENU_IIT)
node("IIT", "IIT/lic-tech", "licence", "groupe", "Licences Technologiques", "", "", "", MENU_IIT)
node("IIT", "IIT/lic-tech/seier", "licence", "programme", "Licence en Systèmes Électriques Intelligents & Énergies Renouvelables", "IIT/lic-tech", "licence-en-systemes-electriques-intelligents-energies-renouvelables/", "", MENU_IIT)
node("IIT", "IIT/lic-tech/meca", "licence", "programme", "Licence en Mécatronique & Systèmes Intelligents", "IIT/lic-tech", "licence-en-mecatronique-systemes-intelligents/", "", MENU_IIT)
node("IIT", "IIT/lic-info", "licence", "groupe", "Licence en informatique", "", "", "IIT-LIC-INFO",
     "menu IIT (groupe) ; catalogue IIT-LIC-INFO porte le même nom et pointe vers la page du parcours GL")
node("IIT", "IIT/lic-info/reseaux", "licence", "specialite", "Réseaux et Cybersécurité", "IIT/lic-info", "reseaux-et-cybersecurite/", "", MENU_IIT)
node("IIT", "IIT/lic-info/embarques", "licence", "specialite", "Systèmes Embarqués & IoT", "IIT/lic-info", "systemes-embarques-internet-des-objets-iot/", "", MENU_IIT)
node("IIT", "IIT/lic-info/bigdata", "licence", "specialite", "Big Data et Analyse de Données", "IIT/lic-info", "big-data-et-analyse-de-donnees/", "", MENU_IIT)
node("IIT", "IIT/lic-info/gl", "licence", "specialite", "Génie Logiciel et Systèmes Intelligents", "IIT/lic-info", "genie-logiciel-systemes-intelligents/", "", MENU_IIT + " ; catalogue admission_source_url")
node("IIT", "IIT/mastere", "mastere", "programme", "Mastère Industrie 4.0", "", "mastere/", "", MENU_IIT)
node("IIT", "IIT/ing/civil", "ingenieur", "programme", "Génie Civil", "", "filieres-ingenieur/genie-civil/", "", MENU_IIT)
node("IIT", "IIT/ing/procedes", "ingenieur", "programme", "Génie des procédés", "", "genie-des-procedes/", "", MENU_IIT)
node("IIT", "IIT/ing/info", "ingenieur", "programme", "Génie Informatique", "", "filieres-ingenieur/genie-informatique-2/", "IIT-ING-GL", MENU_IIT + " ; catalogue (nom et domaine « Génie informatique »)")
node("IIT", "IIT/ing/meca", "ingenieur", "programme", "Génie Mécanique", "", "filieres-ingenieur/genie-mecanique-2/", "", MENU_IIT)
node("IIT", "IIT/ing/indus", "ingenieur", "programme", "Génie Industriel", "", "filieres-ingenieur/genie-industriel-2/", "", MENU_IIT)
# --- ISB -----------------------------------------------------------------------------------------
node("ISB", "ISB/lic/lba", "licence", "programme", "Business Administration (ENG)", "", "program-lba/", "", MENU_ISB)
node("ISB", "ISB/lic/bi", "licence", "programme", "Business Intelligence (Bilingue)", "", "business-intelligence/", "", MENU_ISB)
node("ISB", "ISB/lic/lng", "licence", "programme", "Licence nationale en gestion (LNG)", "", "lng/", "ISB-LIC-GEST", MENU_ISB + " ; catalogue admission_source_url")
for k, nm, p in [("management", "Management", "management/"), ("compta", "Comptabilité", "comptabilite/"),
                 ("finance", "Finance", "finance/"), ("logistique", "Logistique et production", "logistique-et-production/"),
                 ("marketing", "Marketing", "marketing/"), ("grh", "Ressources humaines", "ressources-humaines/")]:
    in_cat = k != "logistique"
    node("ISB", f"ISB/lic/lng/{k}", "licence", "specialite", nm, "ISB/lic/lng", p, "",
         LIST_ISB + (" ; spécialité du catalogue ISB-LIC-GEST" if in_cat else " ; absente du catalogue"))
node("ISB", "ISB/lic/eco", "licence", "programme", "Business Economics (FR)", "", "business-economics-2/", "", MENU_ISB)
node("ISB", "ISB/lic/droit-prive", "licence", "programme", "Droit privé (FR)", "", "droit-prive-2/", "", MENU_ISB)
node("ISB", "ISB/lic/droit-affaires", "licence", "programme", "Droit des affaires (FR)", "", "droit-des-affaires-2/", "", MENU_ISB)
node("ISB", "ISB/mas/mba", "mastere", "programme", "Master in Business Administration (MBA)", "", "program-mba/", "", MENU_ISB)
node("ISB", "ISB/mas/mmd", "mastere", "programme", "Mastère en Marketing Digital (FR)", "", "mmd/", "", MENU_ISB)
node("ISB", "ISB/mas/mpc", "mastere", "programme", "Mastère en Comptabilité (FR)", "", "program-mpc/", "", MENU_ISB)
node("ISB", "ISB/mas/minf", "mastere", "programme", "Mastère Finance d'Entreprise et Ingénierie Financière (FR)", "", "program-minf/", "", MENU_ISB)
node("ISB", "ISB/mas/mmd-en", "mastere", "programme", "MSc in Digital Marketing (ENG)", "", "mmd-en/", "", MENU_ISB)
node("ISB", "ISB/mas/msf", "mastere", "programme", "MSc in Finance (ENG)", "", "program-msf/", "", MENU_ISB)
# Entrées officielles SANS page dans le corpus (couverture à demander, rien n'est inventé).
node("ISB", "ISB/mas/droit-affaires-en", "mastere", "programme", "Co-constructed Professional Master's Degree in Business Law", "", "master-in-business-law-english/", "", MENU_ISB + " ; page absente du corpus")
node("ISB", "ISB/lic/lien-incoherent", "licence", "programme", "« Transport et Logistique (FR) » (libellé du listing)", "", "licence-nationale-en-ingenierie-economique-et-financiere/", "",
     LIST_ISB + " ; le libellé annonce Transport et Logistique, l'URL parle d'ingénierie économique et financière, page absente du corpus : à confirmer")

# Aliases : (url path) -> (node_id, statut, confiance, motif). Doublons PROBABLES : à confirmer.
A = {
    "programme-lba/": ("ISB/lic/lba", "doublon_probable", "haute", "même titre « Licence Business Administration en Tunisie » que program-lba"),
    "droit-des-affaires/": ("ISB/lic/droit-affaires", "doublon_probable", "haute", "même titre que droit-des-affaires-2"),
    "filieres-ingenieur/ingenierie-genie-civil/": ("IIT/ing/civil", "doublon_probable", "moyenne", "titre « Génie Civil » identique, autre URL, hors menu"),
    "filieres-ingenieur/genie-des-procedes/": ("IIT/ing/procedes", "doublon_probable", "moyenne", "titre « Génie des Procédés » identique, autre URL, hors menu"),
    "filieres-ingenieur/genie-industriel/": ("IIT/ing/indus", "doublon_probable", "moyenne", "titre « Génie Industriel » identique, autre URL, hors menu"),
    "filieres-ingenieur/genie-informatique/": ("IIT/ing/info", "doublon_probable", "moyenne", "titre « Génie Informatique » identique, autre URL, hors menu"),
    "filieres-ingenieur/genie-mecanique/": ("IIT/ing/meca", "doublon_probable", "moyenne", "titre « Génie Mécanique » identique, autre URL, hors menu"),
    "finance-dentreprise-et-ingenierie-financiere/": ("ISB/mas/minf", "doublon_probable", "moyenne", "titre « Mastère Finance & Ingénierie Financière » proche de program-minf"),
    "digital-marketing/": ("ISB/mas/mmd", "doublon_probable", "moyenne", "titre « Mastère Digital Marketing » proche de mmd"),
    "comptabilite-3/": ("ISB/mas/mpc", "doublon_probable", "faible", "« Mastère Comptabilité » proche de « Mastère Professionnel en Comptabilité » ; nom exact différent"),
}
# Pages de formation hors menu et hors listing, sans équivalent sûr : ambiguës ou orphelines.
AMB = {
    "licences/genie-logiciel-et-systeme-dinformation/": "IIT/lic-info/gl", "licence-genie-logiciel-et-systheme-dinformation/": "IIT/lic-info/gl",
    "licences/management-des-systemes-industriels/": "", "licences/licence-en-management-des-systemes-industriels/": "",
    "ingenierie-economique-et-financiere/": "", "licence-nationale-en-droit/": "",
    "management-et-marketing-des-produits-agroalimentaires/": "", "marketing-distribution-et-relation-client/": "",
    "audit-interne/": "", "finance-islamique/": "",
}
INSTITUTION_HINT = [
    (r"contact", "contact"), (r"(a-propos|/isb/$|missions|campus|groupe-nau|politique|accred)", "presentation"),
    (r"(test/|pre-inscription|inscription|bourse|frais)", "admission_generale"),
    (r"(international|mobilite|partenar|projet|nos-etudiants-a-l|visite-ambassadeur|partenariat|partnership)", "international"),
    (r"(stage|cellule|pcp|alumni|nostalgie|job-fair|language-lounge|intensive-english|vie-estudiantine)", "vie_etudiante_carriere"),
    (r"(recherche|sfax-tech|augmented|how-to|coursera|reprise|loi-de-finance|foire|isb-offre|isb-se-soucie|entrepreneur|enterpreneurship)", "actualite_ou_recherche"),
    (r"licences-program", "liste_formations"),
]


def sql(q: str) -> list[dict]:
    cmd = ["docker", "exec", "-i", "smartcampus-db-1", "psql", "-U", "smartcampus", "-d", "smartcampus_demo",
           "-c", f"BEGIN READ ONLY; COPY ({q}) TO STDOUT WITH CSV HEADER; ROLLBACK;"]
    out = subprocess.run(cmd, capture_output=True, check=True, encoding="utf-8").stdout
    body = out.split("\n", 1)[1] if out.startswith("BEGIN") else out
    return [r for r in csv.DictReader(io.StringIO(body)) if r.get("uri")]  # drops the ROLLBACK line


docs = sql(
    "select i.code inst, d.source_uri uri, d.title, d.id::text id, "
    "(select count(*) from document_fragments f where f.document_id=d.id and f.is_current) frags "
    "from documents d join institutions i on i.id=d.institution_id where d.status='active' order by 1,2")
by_path = {n["path"]: nid for nid, n in N.items() if n["path"]}
rows, counts = [], Counter()
for d in docs:
    path = re.sub(r"^https?://(www\.)?(iit|isb)\.tn/", "", d["uri"])
    nid = by_path.get(path)
    if nid and N[nid]["inst"] == d["inst"]:
        status, conf, why, target = "apparie", "haute", "URL = noeud canonique du menu ou du listing officiel", nid
    elif path in A:
        target, status, conf, why = A[path]
    elif path in AMB:
        target, status, conf, why = AMB[path], "ambigu", "n/a", "page de formation absente du menu et du listing ; équivalent non certain (choisir avec le site)"
    else:
        target, status, conf = "", "institution", "haute"
        why = next((f"page non rattachée à une formation ({k})" for rx, k in INSTITUTION_HINT if re.search(rx, path)),
                   "page non rattachée à une formation (hors menu des formations)")
    n = N.get(target, {})
    rows.append(dict(institution=d["inst"], url=d["uri"], title=d["title"], fragments=d["frags"], statut=status,
                     confiance=conf, noeud=target, niveau=n.get("level", ""), type=n.get("kind", ""),
                     formation=n.get("name", ""), parent=n.get("parent", ""), code_catalogue=n.get("catalogue", ""),
                     preuve=n.get("evidence", "") if status != "institution" else "", motif=why))
    counts[status] += 1

with (OUT / "mapping-pages.csv").open("w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter=";")
    w.writeheader(); w.writerows(rows)
with (OUT / "mapping-nodes.csv").open("w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f, delimiter=";")
    w.writerow(["noeud", "etablissement", "niveau", "type", "nom", "parent", "url_canonique", "code_catalogue", "preuve", "pages_du_corpus"])
    for nid, n in N.items():
        pages = [r["url"] for r in rows if r["noeud"] == nid]
        w.writerow([nid, n["inst"], n["level"], n["kind"], n["name"], n["parent"],
                    (IIT if n["inst"] == "IIT" else ISB) + n["path"] if n["path"] else "", n["catalogue"], n["evidence"], " | ".join(pages)])

frag = Counter()
for r in rows:
    frag[r["statut"]] += int(r["fragments"])
no_page = [nid for nid, n in N.items() if n["kind"] != "groupe" and not any(r["noeud"] == nid and r["statut"] == "apparie" for r in rows)]
summary = dict(pages=len(rows), fragments=sum(frag.values()), pages_par_statut=dict(counts), fragments_par_statut=dict(frag),
               noeuds_canoniques=len(N), noeuds_formation_sans_page_canonique=no_page,
               programmes_catalogue=4, noeuds_avec_code_catalogue=sorted(n["catalogue"] for n in N.values() if n["catalogue"]))
(OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), "utf-8")
print(json.dumps(summary, ensure_ascii=False, indent=1))
