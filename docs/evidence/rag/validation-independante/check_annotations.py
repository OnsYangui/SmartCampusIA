"""Report missing human validations. Never fills anything. Exit 1 while any blocking item is missing.

    python check_annotations.py            # status
    python check_annotations.py --reveal   # also unblind the paired review (only when it is complete)
"""
import csv
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

H = Path(__file__).resolve().parent
rd = lambda p: list(csv.DictReader(p.open(encoding="utf-8-sig"), delimiter=";")) if p.exists() else []  # noqa: E731
block = 0
norm = lambda u: u.strip().lower().replace("http://", "https://").rstrip("/")  # noqa: E731

fz = subprocess.run([sys.executable, str(H / "freeze_v2.py"), "--check"], capture_output=True, text=True, encoding="utf-8")
print(f"[0] gel de l'évaluation : {fz.stdout.strip() or fz.stderr.strip()[:120]}")
block += fz.returncode

pg = rd(H / "revue-pages-probables.csv")
D = "DECISION (confirmer/rejeter/corriger)"
no = [r for r in pg if not r[D].strip()]
nov = [r for r in pg if r[D].strip() and not r["valide_par (nom+role)"].strip()]
nocorr = [r for r in pg if r[D].strip() == "corriger" and not r["noeud_ou_relation_corrige"].strip()]
print(f"[1] pages à valider : {len(pg)} ; décisions manquantes {len(no)} ; sans validateur {len(nov)} ; « corriger » sans correction {len(nocorr)} ; "
      f"décisions : {dict(Counter(r[D] for r in pg if r[D].strip()))}")
block += len(no) + len(nov) + len(nocorr)

key = rd(H / "appariee" / "CLE-INTERNE-ne-pas-distribuer.csv")
av = rd(H / "appariee" / "avis-relecteurs.csv")
by = defaultdict(list)
for a in av:
    by[a["pair_id"]].append(a)
miss = [k["pair_id"] for k in key if not by[k["pair_id"]]]
one = [k["pair_id"] for k in key if len(by[k["pair_id"]]) == 1]
dis = sum(1 for v in by.values() if len(v) > 1 and any(v[0][f] != v[1][f] for f in ("exact_A", "exact_B", "citation_A", "citation_B")))
ctrl = [k["pair_id"] for k in key if k["type"] == "controle_identique" and len({(a["exact_A"], a["exact_B"]) for a in by[k["pair_id"]]}) == 1 and by[k["pair_id"]]
        and by[k["pair_id"]][0]["exact_A"] != by[k["pair_id"]][0]["exact_B"]]
print(f"[2] relecture appariée à l'aveugle : {len(key)} paires ; sans aucun avis {len(miss)} ; avec un seul relecteur {len(one)} (2 recommandés) ; "
      f"paires en désaccord entre relecteurs {dis} ; contrôles identiques notés différemment {len(ctrl)}")
block += len(miss)

rep = rd(H / "appariee" / "CLE-INTERNE-echantillon-representatif.csv")
ra = defaultdict(list)
for a_ in rd(H / "appariee" / "avis-echantillon.csv"):
    ra[a_["rep_id"]].append(a_)
need_same = [r["rep_id"] for r in rep if r["type"] == "identique" and not ra[r["rep_id"]]]
need_diff = [r["rep_id"] + "→" + r["ref_pair_id"] for r in rep if r["type"] == "difference" and not by[r["ref_pair_id"]]]
print(f"[2b] échantillon représentatif : {len(rep)} questions tirées au hasard parmi {rep[0]['population'] if rep else '?'} ; réponses identiques sans avis {len(need_same)} ; "
      f"réponses différentes dont la paire n'est pas relue {len(need_diff)}")
block += len(need_same) + len(need_diff)

st = rd(H / "modele-questions-etudiants.csv")
att = rd(H / "appariee" / "avis-pages-attendues.csv")
roles = defaultdict(dict)
for a in att:
    roles[a["id"]][a["role"]] = a
for cat in ("answerable", "unanswerable", "wrong_institution"):
    v = [r for r in st if r["categorie"] == cat]
    wq = [r for r in v if r["question"].strip()]
    both = [r for r in wq if len(roles[r["id"]]) == 2]
    agree = [r for r in both if roles[r["id"]]["1"]["verdict"] == roles[r["id"]]["2"]["verdict"]
             and (roles[r["id"]]["1"]["verdict"] != "trouve" or norm(roles[r["id"]]["1"]["url_page_attendue"]) == norm(roles[r["id"]]["2"]["url_page_attendue"]))]
    ok = [r for r in v if r["valide_pour_jeu(oui/non)"].strip().lower() == "oui"]
    print(f"[3] {cat:18} prévues {len(v):3} | écrites+attestées {len(wq):3} | 2 relecteurs {len(both):3} | accord {len(agree):3} | validées pour le jeu {len(ok):3}")
    block += len(v) - len(ok)

rel = rd(H.parent / "comparison" / "relecture-humaine.csv")
print(f"[i] ancienne relecture non appariée (information, non bloquante) : {sum(1 for r in rel if r['human_exact'].strip())}/{len(rel)} annotées")
print("\nRésultat :", "COMPLET" if not block else f"INCOMPLET ({block} élément(s) bloquant(s))")
if "--reveal" in sys.argv:
    if miss:
        print("Dévoilement refusé : relecture appariée incomplète.")
    else:
        tal = defaultdict(Counter)
        for k in key:
            for a in by[k["pair_id"]]:
                for side in ("A", "B"):
                    arm = k["bras_" + side]
                    tal[arm]["n"] += 1
                    tal[arm]["exact_" + a["exact_" + side]] += 1
                    tal[arm]["citation_" + a["citation_" + side]] += 1
                    tal[arm]["repond_" + a["repond_" + side]] += 1
                tal[k["bras_A"] if a["preference"] == "A" else k["bras_B"] if a["preference"] == "B" else "egal"]["prefere"] += 1
        for arm, c in tal.items():
            print(arm, dict(c))
        if not (need_same or need_diff):
            r2 = defaultdict(Counter)  # representative sample: identical answers count for both systems
            for r in rep:
                if r["type"] == "identique":
                    for v in ra[r["rep_id"]]:
                        for arm in ("B0", "H+S v2"):
                            r2[arm]["n"] += 1
                            r2[arm]["exact_" + v["exact"]] += 1
                            r2[arm]["citation_" + v["citation"]] += 1
                            r2[arm]["repond_" + v["repond"]] += 1
                else:
                    k = next(x for x in key if x["pair_id"] == r["ref_pair_id"])
                    for v in by[k["pair_id"]]:
                        for side in ("A", "B"):
                            arm = k["bras_" + side]
                            r2[arm]["n"] += 1
                            r2[arm]["exact_" + v["exact_" + side]] += 1
                            r2[arm]["citation_" + v["citation_" + side]] += 1
                            r2[arm]["repond_" + v["repond_" + side]] += 1
            print("Échantillon représentatif (40 questions, tirage aléatoire simple) :")
            for arm, c in r2.items():
                print(" ", arm, dict(c))
sys.exit(1 if block else 0)
