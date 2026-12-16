"""Final mapping of the 52 programme pages: confirmed / probable / ambiguous, with evidence.

Rules fixed before applying (strict filtering uses `confirme` only):
  confirme : the link is stated by an official structural source (menu, listing, catalogue URL, or an
             official page text), OR a duplicate whose title equals the node label, whose content ranks
             first among the school's pages (TF-IDF) and whose modification date is older.
  probable : one weaker source (title or page heading alone, content rank 1 without title match, or
             a title equal to a node but weak content).
  ambigu   : contradictory sources, or an equally good competing node.
Reads mapping-pages.csv, mapping-nodes.csv, duplicates.csv. Writes mapping-final.csv. No database access.
"""

import csv
from pathlib import Path

HERE = Path(__file__).parent
MAPD = HERE.parent / "mapping"
rd = lambda p: list(csv.DictReader(p.open(encoding="utf-8-sig"), delimiter=";"))  # noqa: E731
pages, nodes, dups = rd(MAPD / "mapping-pages.csv"), {r["noeud"]: r for r in rd(MAPD / "mapping-nodes.csv")}, {
    r["url"]: r for r in rd(HERE / "duplicates.csv")}

LNG_TEXT = "texte officiel https://isb.tn/lng/ : « Comptabilité dès la 2e année … en 3e année Finance, Marketing, Management ou GRH »"
# Page-defined nodes: the page's own heading names the level and the programme; not in the current menu.
PAGE_NODE = {
    "isb.tn/audit-interne/": ("ISB/mas/audit-interne", "mastere", "Mastère professionnel en audit interne", "titre de section de la page : « MASTÈRE PROFESSIONNEL EN AUDIT INTERNE » ; absent du menu actuel"),
    "isb.tn/finance-islamique/": ("ISB/mas/finance-islamique", "mastere", "Mastère professionnel en finance islamique", "titre de section : « MASTÈRE PROFESSIONNEL EN FINANCE ISLAMIQUE » ; absent du menu actuel"),
    "isb.tn/ingenierie-economique-et-financiere/": ("ISB/lic/ing-eco-fin", "licence", "Licence nationale en ingénierie économique et financière", "titre de section : « LICENCE NATIONALE EN INGÉNIERIE ÉCONOMIQUE ET FINANCIÈRE » ; le listing officiel pointe une URL voisine avec le libellé contradictoire « Transport et Logistique »"),
    "isb.tn/licence-nationale-en-droit/": ("ISB/lic/droit-national", "licence", "Licence nationale en droit", "titre de section : « LICENCE NATIONALE EN DROIT » ; lien avec Droit privé / Droit des affaires non établi"),
    "isb.tn/management-et-marketing-des-produits-agroalimentaires/": ("ISB/lic/agro", "licence", "Management et marketing des produits agroalimentaires", "titre de la page « Licence … » seul ; la section ne donne pas le niveau"),
    "iit.tn/licences/licence-en-management-des-systemes-industriels/": ("IIT/lic/msi", "licence", "Licence en management des systèmes industriels", "titre de la page et chemin /licences/ ; absent du menu actuel"),
    "iit.tn/licences/management-des-systemes-industriels/": ("IIT/lic/msi", "licence", "Licence en management des systèmes industriels", "chemin /licences/ ; même nom que la page voisine, équivalence entre les deux non vérifiée ; absent du menu actuel"),
}
# Overrides for duplicate / ambiguous pages after content comparison (see duplicates.csv).
DUP = {
    "filieres-ingenieur/genie-des-procedes/": "confirme", "filieres-ingenieur/genie-industriel/": "confirme",
    "filieres-ingenieur/genie-mecanique/": "confirme", "filieres-ingenieur/ingenierie-genie-civil/": "confirme",
    "filieres-ingenieur/genie-informatique/": "probable",  # content rank 2 (0.15 vs 0.17)
    "comptabilite-3/": "probable", "finance-dentreprise-et-ingenierie-financiere/": "probable",
    "droit-des-affaires/": "probable", "programme-lba/": "probable",
    "digital-marketing/": "ambigu",  # as close to the English MSc page (mmd-en) as to the French one (mmd)
}
OUT = []
for p in pages:
    path = p["url"].split(".tn/")[1]
    key = p["url"].split("://")[1].replace("www.", "")
    if p["statut"] == "institution":
        continue
    row = dict(url=p["url"], institution=p["institution"], titre=p["title"], fragments=p["fragments"], statut_final="", niveau="",
               type="", formation="", noeud="", parent="", parent_statut="", doublon_de="", conflit="", preuve="")
    if p["statut"] == "apparie":
        n = nodes[p["noeud"]]
        row.update(statut_final="confirme", niveau=n["niveau"], type=n["type"], formation=n["nom"], noeud=p["noeud"],
                   parent=n["parent"], parent_statut="confirme" if n["parent"] else "", preuve=n["preuve"])
        if n["parent"].startswith("ISB/lic/lng") and p["noeud"].endswith("logistique"):
            row.update(parent_statut="non_confirme", conflit="le texte officiel de /lng/ ne nomme pas ce parcours : rattachement à la licence de gestion non établi",
                       preuve=n["preuve"])
        elif n["parent"] == "ISB/lic/lng":
            row["preuve"] = n["preuve"] + " ; " + LNG_TEXT
        if p["noeud"] == "IIT/prepa":
            row.update(conflit="CONFLIT DE CONTENU : cette page (modifiée 2024-06-07, 5800DT/2900€, 2 ans, contact factice) contredit https://iit.tn/prepa/ (menu officiel, modifiée 2026-11-21, 556DT/9 mois, 234€). Identité du programme confirmée (même titre, catalogue) ; la page à jour n'est pas publiée. Arbitrage éditorial requis, non tranché ici.")
    elif p["statut"] == "doublon_probable":
        d, n = dups[p["url"]], nodes[p["noeud"]]
        st = DUP[path]
        row.update(statut_final=st, niveau=n["niveau"], type=n["type"], formation=n["nom"], noeud=p["noeud"], parent=n["parent"],
                   parent_statut="confirme" if st == "confirme" else "", doublon_de=d["cible_url"],
                   preuve=f"doublon de {d['cible_url']} : cosinus TF-IDF {d['cosinus_cible']} (rang {d['rang_cible_parmi_pages_etablissement']} sur les pages de l'établissement) ; modifiée {d['modifie_ici']} contre {d['modifie_cible']} ; {p['motif']}")
        if st == "ambigu":
            row.update(noeud="", niveau="", formation="", type="", parent="", parent_statut="",
                       conflit="aussi proche de la version anglaise https://isb.tn/mmd-en/ (cosinus 0,16) que de la française https://isb.tn/mmd/ (0,13)")
    else:  # ambigu
        if key in PAGE_NODE:
            nid, lvl, name, ev = PAGE_NODE[key]
            row.update(statut_final="probable", niveau=lvl, type="programme", formation=name, noeud=nid, preuve=ev)
            if "ingenierie-economique" in key:
                row["conflit"] = "relation avec le lien du listing officiel (libellé « Transport et Logistique », page absente du corpus) non établie"
        elif key == "iit.tn/licence-genie-logiciel-et-systheme-dinformation/":
            d = dups[p["url"]]
            row.update(statut_final="probable", niveau="licence", type="specialite", formation="Génie Logiciel et Systèmes Intelligents",
                       noeud="IIT/lic-info/gl", parent="IIT/lic-info", doublon_de=d["cible_url"],
                       preuve=f"contenu : cosinus {d['cosinus_cible']}, rang 1 ; modifiée {d['modifie_ici']} contre {d['modifie_cible']}",
                       conflit="le titre dit « Système d'Information », le menu dit « Systèmes Intelligents » : même parcours non établi")
        elif key == "iit.tn/licences/genie-logiciel-et-systeme-dinformation/":
            row.update(statut_final="ambigu", niveau="licence", conflit="même titre que la page voisine licence-genie-logiciel-…, contenu peu proche de la page du menu (rang 6) : équivalence non établie")
        elif key == "isb.tn/marketing-distribution-et-relation-client/":
            row.update(statut_final="ambigu", conflit="titre de la page : « Licence » ; titre de section : « MASTÈRE PROFESSIONNEL EN MARKETING : DISTRIBUTION ET RELATION CLIENT » : niveau contradictoire")
        else:
            raise SystemExit(f"unhandled page: {key}")
    OUT.append(row)

with (HERE / "mapping-final.csv").open("w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(OUT[0]), delimiter=";")
    w.writeheader(); w.writerows(OUT)
from collections import Counter
print(len(OUT), "pages de formation ;", dict(Counter(r["statut_final"] for r in OUT)))
print("par établissement :", dict(Counter((r["institution"], r["statut_final"]) for r in OUT)))
print("fragments :", dict(sum((Counter({r["statut_final"]: int(r["fragments"])}) for r in OUT), Counter())))
