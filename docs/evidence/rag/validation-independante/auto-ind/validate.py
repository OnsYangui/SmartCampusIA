"""Stage 3: integrity + quality validation of AUTO-IND and generation manifest. No benchmark; read-only.
    python validate.py            # -> VALIDATION-AUTO-IND.json, MANIFESTE-GENERATION.json, SHA256-DATASET.txt
"""
import json
import platform
import re
import subprocess
import sys
import urllib.request
from collections import Counter

sys.argv = [sys.argv[0], "A"]  # importing generate loads data only; its main() is not called
import generate as G  # noqa: E402
from common import HERE, MODEL, OLLAMA, PROMPT_VERSION, alnum, cosine, grams, sha256_file, sha256_text  # noqa: E402

load = lambda n: [json.loads(x) for x in (HERE / n).open(encoding="utf-8")] if (HERE / n).exists() else []  # noqa: E731
draws = {"A": load("AUTO-IND-A.jsonl"), "B": load("AUTO-IND-B.jsonl")}
diag = load("AUTO-IND-D.jsonl")
items = [i for d in draws.values() for i in d]
P = {p["url"]: p for p in G.PAGES}
res, fails = [], []


def chk(name: str, ok: bool, detail: str = "") -> None:
    res.append({"controle": name, "ok": bool(ok), "detail": detail})
    if not ok:
        fails.append(name)


COMMON = ["id", "draw", "type", "lang", "origin", "model", "prompt_version", "seed", "question", "history"]
REQ = {"answerable": ["evidence", "evidence_pass2", "source_page", "expected_urls", "expected_slugs"], "unanswerable": ["facet", "expected"],
       "wrong_institution": ["named_institution", "true_institution", "programme_page", "expected"]}
bad = [i["id"] for i in items + diag if any(k not in i for k in COMMON + REQ[i["type"]]) or i["origin"] != "IA" or i["model"] != MODEL]
chk("schema complet, origin=IA, modèle local", not bad, str(bad[:5]))
chk("identifiants uniques", len({i["id"] for i in items + diag}) == len(items + diag))
chk("tirage A inchangé (SHA-256 gelé avant correction)", sha256_file(HERE / "AUTO-IND-A.jsonl") == (HERE / "A-FROZEN.sha256").read_text().split()[0])
q = load("quarantaine-B.jsonl")
chk("quarantaine tracée (11 éléments avec motif) et absente du jeu B", len(q) == 11 and all(x.get("quarantaine_motif") for x in q) and not {x["id"] for x in q} & {i["id"] for i in draws["B"]})
pre = {x["id"]: x for x in load("AUTO-IND-B.pre-correction3.jsonl")}
newb = [i for i in draws["B"] if i["id"] not in pre]
chk("B : les questions conservées sont identiques à la version pré-correction ; les nouvelles viennent de l'espace de graines 8000",
    all(pre[i["id"]] == i for i in draws["B"] if i["id"] in pre) and all(800000 <= i["seed"] - 200000000 < 900000 for i in newb) and len(draws["B"]) - len(newb) == 217,
    f"{len(newb)} nouvelles ; {len(draws['B']) - len(newb)} conservées")
# composition
short = {}
for d, rows in draws.items():
    c = Counter((i["type"], i["lang"]) for i in rows)
    for t, q in G.QUOTA.items():
        for lg, n in q.items():
            if c[(t, lg)] != n:
                short[f"{d}/{t}/{lg}"] = f"{c[(t, lg)]}/{n}"
chk("composition conforme aux quotas (160/40/20 par tirage)", not short, f"écarts : {short}")
# answerable: evidence verbatim in snapshot AND indexed text, pages reachable
ba = []
for i in items + diag:
    if i["type"] != "answerable":
        continue
    a = alnum(i["evidence"])
    for u in i["expected_urls"]:
        p = P.get(u)
        if not p or p["http"] != 200 or a not in alnum(p["text"]) or a not in alnum(p["db_text"]):
            ba.append((i["id"], u))
    if i["source_page"] not in i["expected_urls"] or len(i["expected_urls"]) > 3 or len(i["evidence"]) < 25:
        ba.append((i["id"], "source/longueur"))
chk("preuves littérales dans l'instantané ET le texte indexé, pages joignables", not ba, str(ba[:5]))
prim = [i for i in items if not i.get("has_excluded_page")]
exc = [i["id"] for i in items if i.get("has_excluded_page") or i.get("source_page") in G.EXCLUDED or i.get("programme_page") in G.EXCLUDED or i.get("context_page") in G.EXCLUDED]
chk("aucun élément principal ne s'appuie sur les 10 pages incertaines/ambiguës", not any(set(i.get("expected_urls", [])) & G.EXCLUDED for i in prim) and not exc, f"{len(exc)} signalé(s) : {exc[:5]}")
# unanswerable / wrong institution recomputation
fa = [i["id"] for i in items if i["type"] == "unanswerable" and any(re.search(i["facet_absence_pattern"], G.alnum_free(p["text"] + " " + p["db_text"])) for p in G.PAGES)]
chk("sujets « sans réponse » absents de tout le corpus", not fa, str(fa[:5]))
fw = []
for i in items:
    if i["type"] == "wrong_institution":
        core = {w for w in G.words(i["programme"]) if len(w) > 3} - set("licence master mastere professionnel national nationale ingenieur cycle genie".split())
        if i["named_institution"] == i["true_institution"] or not core or any(core <= set(G.words(p["title"] + " " + p["text"])) for p in G.PAGES if p["institution"] == i["named_institution"] and p["http"] == 200):
            fw.append(i["id"])
chk("« mauvais établissement » : programme absent de l'établissement nommé", not fw, str(fw[:5]))
# language
bl = [i["id"] for i in items + diag if not G.lang_ok(i["question"], i["lang"])]
chk("langue/écriture conforme au quota", not bl, str(bl[:8]))
# Arabic fix: every answerable AR question must come from the FR-base + rewrite path and pass the script/language check
ar = [i for i in items if i["lang"] == "AR" and i["type"] == "answerable"]
arbad = [i["id"] for i in ar if "question_fr" not in i or not G.lang_ok(i["question"], "AR") or len(re.findall(r"[؀-ۿ]", i["question"])) < 8
         or any(a_ in i["question_fr"] and a_ not in i["question"] for a_ in ("IIT", "ISB"))]
chk("correctif arabe : toutes les questions AR avec réponse passent par base FR + réécriture et sont en écriture arabe", len(ar) == 30 * 2 and not arbad,
    f"{len(ar)} questions AR avec réponse (attendu 60) ; échecs : {arbad[:8]}")
# leak and duplicates
gs = {i["id"]: grams(i["question"]) for i in items + diag}
leak = sorted(((max(cosine(gs[i["id"]], d) for d in G.DEVG), i["id"]) for i in items + diag), reverse=True)
chk("aucune fuite des questions de développement (cosinus 3-grammes < 0,75)", leak[0][0] < 0.75, f"max {leak[0][0]:.2f} ({leak[0][1]}) ; ≥0,6 : {sum(1 for s, _ in leak if s >= 0.6)}")
ids = list(gs)
pairs = sorted(((cosine(gs[a], gs[b]), a, b) for n, a in enumerate(ids) for b in ids[n + 1:]), reverse=True)[:3]
chk("aucun doublon ni quasi-doublon interne (cosinus < 0,75)", pairs[0][0] < 0.75, f"max {pairs[0][0]:.2f} {pairs[0][1:]}")
spansA = {alnum(i["evidence"]) for i in draws["A"] if i["type"] == "answerable"}
shared = [i["id"] for i in draws["B"] if i["type"] == "answerable" and alnum(i["evidence"]) in spansA]
chk("tirages A et B indépendants : aucun fait (phrase-preuve) commun", not shared, str(shared))
fu = [i["id"] for i in items if i.get("followup") and len(i["history"]) != 2]
chk("suivis : historique à 2 tours", not fu)
# distributions
dist = {d: {t: dict(Counter(i["lang"] for i in rows if i["type"] == t)) for t in G.QUOTA} for d, rows in draws.items()}
pg = Counter(i["source_page"] for i in items if i["type"] == "answerable")
inst = Counter(P[i["source_page"]]["institution"] for i in items if i["type"] == "answerable")
stats = {"distribution": dist, "pages_distinctes_answerable": len(pg), "page_la_plus_utilisee": pg.most_common(3), "etablissements_answerable": dict(inst),
         "multi_source": sum(1 for i in items if i.get("multi_source")), "suivis": sum(1 for i in items if i.get("followup")),
         "diagnostic_incertains": len(diag), "dialecte_synthetique": sum(1 for i in items if i["synthetic_dialect"]),
         "rejets": {d: dict(Counter(r["reason"] for r in load(f"rejets-{d}.jsonl"))) for d in draws}}
(HERE / "VALIDATION-AUTO-IND.json").write_text(json.dumps({"controles": res, "statistiques": stats, "echecs": fails}, ensure_ascii=False, indent=1), encoding="utf-8")
# manifest + hashes : written only if every check passed
for r in res:
    print("OK  " if r["ok"] else "ÉCHEC", r["controle"], "|", r["detail"][:150])
if fails:
    print("VALIDATION ÉCHOUÉE : manifeste et hachages NON régénérés.")
    sys.exit(1)

files = [f for f in ["AUTO-IND-A.jsonl", "AUTO-IND-B.jsonl", "AUTO-IND-D.jsonl", "rejets-A.jsonl", "rejets-B.jsonl", "rejets-D.jsonl", "pages.jsonl", "SNAPSHOT-SHA256.txt", "generate.py", "common.py", "snapshot.py",
                                                                       "validate.py", "VALIDATION-AUTO-IND.json", "SCRIPTS-A-B.sha256", "rejets-A-fill.jsonl", "rejets-B-fill.jsonl", "rejets-B-fill6000.jsonl", "rejets-B-fill7000.jsonl", "rejets-B-fill8000.jsonl", "AUTO-IND-B.pre-correction3.jsonl", "sensitivity.py", "SENSIBILITE-exclusion-faits-equivalents.json", "AUTO-IND-B.pre-correction2.jsonl", "audit-croise-A-B.json", "audit_cross.py", "LIMITES-METHODOLOGIQUES.md", "generate.AB.py.txt", "quarantaine-B.jsonl", "A-FROZEN.sha256", "AUTO-IND-B.pre-correction.jsonl"] if (HERE / f).exists()]
try:
    tags = json.load(urllib.request.urlopen(f"{OLLAMA}/api/tags", timeout=5))["models"]
    digest = next(m["digest"] for m in tags if m["name"] == MODEL)
except Exception:  # noqa: BLE001
    digest = "indisponible"
gpu = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"], capture_output=True, text=True).stdout.strip()
man = {"genere_le": __import__("datetime").datetime.now().isoformat(timespec="seconds"), "origine_des_questions": "IA (modèle local, aucune question étudiante ni annotation humaine)",
       "modele": MODEL, "modele_digest": digest, "options_ollama": {"temperature": 0.7, "temperature_passe2": 0.0, "temperature_reecriture_dialecte": 0.3, "num_ctx": 4096, "num_predict": 350, "think": False, "format": "json"},
       "prompt_version": PROMPT_VERSION, "prompts_sha256": sha256_text(json.dumps(G.PROMPTS, sort_keys=True, ensure_ascii=False)), "exemples_dialecte": "rédigés par l'assistant (non issus d'étudiants) : voir generate.SHOTS",
       "graines": {"A": 1000, "B": 2000, "D": 3000, "graine_item": "BASE*100000 + slot*100 + tentative (champ seed de chaque élément)"}, "tentatives_max_par_slot": G.MAX_ATTEMPTS,
       "corpus": {"pages": len(G.PAGES), "http200": sum(p["http"] == 200 for p in G.PAGES), "pages_exclues_du_principal": sorted(G.EXCLUDED), "snapshot_sha256_file": sha256_file(HERE / "SNAPSHOT-SHA256.txt")},
       "materiel": {"gpu": gpu, "python": platform.python_version(), "os": platform.platform()},
       "deviation_du_plan": "pages attendues = toutes les pages (≤ 3) contenant la phrase-preuve mot pour mot (snapshot ET texte indexé), au lieu de jumelles par similarité TF-IDF ≥ 0,85 : plus strict, texte seul",
       "hachages": {f: sha256_file(HERE / f) for f in files}}
(HERE / "MANIFESTE-GENERATION.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
(HERE / "SHA256-DATASET.txt").write_text("".join(f"{h}  {f}\n" for f, h in man["hachages"].items()), encoding="utf-8")
print(json.dumps({k: stats[k] for k in ("pages_distinctes_answerable", "etablissements_answerable", "multi_source", "suivis", "dialecte_synthetique")}, ensure_ascii=False))
sys.exit(1 if fails else 0)
