"""Stage 2: generate AUTO-IND questions with the LOCAL qwen3.5:4b (all items are labelled origin=IA). No benchmark is run.
    python generate.py A [--limit N] [--out DIR]      # draw A or B
The generator sees ONLY a page excerpt (+ a fixed instruction): never the mapping, the resolver, dev questions or system outputs.
"""
import csv
import json
import random
import re
import sys
import time
import urllib.request
from collections import Counter
from pathlib import Path

from common import HERE, MODEL, OLLAMA, PROMPT_VERSION, VI, alnum, cosine, grams, sha256_text, slug, words

DRAW = sys.argv[1] if len(sys.argv) > 1 else "A"
LIMIT = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else 0
OUT = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else HERE
BASE = {"A": 1000, "B": 2000, "D": 3000}[DRAW]
FILL = "--fill" in sys.argv
OFFSET = int(sys.argv[sys.argv.index("--offset") + 1]) if "--offset" in sys.argv else 5000  # recorded seed namespace of a fill pass  # second pass: only the (type, language) cells that fell short in the first pass
LANGS = {"FR": "en français", "EN": "in English", "AR": "en arabe standard (écriture arabe)",
         "DERJA": "en dialecte tunisien (derja) écrit en lettres arabes, comme on parle en Tunisie",
         "ARABIZI": "en arabizi tunisien : dialecte tunisien écrit en lettres latines et chiffres (3=ع, 7=ح, 9=ق), comme dans un SMS"}
QUOTA_MAIN = {"answerable": {"FR": 40, "EN": 30, "AR": 30, "DERJA": 30, "ARABIZI": 30}, "unanswerable": {k: 8 for k in LANGS}, "wrong_institution": {k: 4 for k in LANGS}}
QUOTA = {"answerable": {"FR": 20}} if DRAW == "D" else QUOTA_MAIN  # D = diagnostic draw on the 10 excluded pages, FR only
FOLLOWUP_SHARE = 0.0 if DRAW == "D" else 0.2
MAX_ATTEMPTS = 10
PROMPTS = {
    "answerable": ("Tu écris des questions d'évaluation pour un assistant d'orientation universitaire. À partir de l'EXTRAIT d'une page officielle, écris UNE question qu'un étudiant poserait, "
                   "{lang}. Règles : la réponse doit se trouver dans l'extrait ; la question doit être naturelle, précise, et contenir le sigle {inst} (en lettres latines) ainsi que le nom du programme ou du sujet, mais sans recopier le titre ; "
                   "ne recopie pas de phrase de l'extrait. Donne aussi 'evidence' : UNE phrase de l'extrait, copiée MOT POUR MOT, qui contient la réponse. "
                   "Réponds uniquement en JSON : {{\"question\": \"...\", \"evidence\": \"...\"}}.\n\nPAGE : {title}\nEXTRAIT :\n{chunk}"),
    "followup": ("Un étudiant vient de demander des informations sur le programme « {prog} » ({inst}). Écris SA QUESTION DE SUIVI, {lang}, courte et naturelle, qui ne nomme PAS le programme "
                 "(elle utilise « il », « elle », « cette formation »…) et dont la réponse se trouve dans l'EXTRAIT. Donne aussi 'evidence' : UNE phrase de l'extrait copiée MOT POUR MOT. "
                 "Réponds uniquement en JSON : {{\"question\": \"...\", \"evidence\": \"...\"}}.\n\nEXTRAIT :\n{chunk}"),
    "evidence": ("EXTRAIT :\n{chunk}\n\nQUESTION : {q}\n\nRecopie MOT POUR MOT la phrase de l'EXTRAIT qui répond à la question. Si aucune phrase ne répond, réponds {{\"evidence\": \"\"}}. "
                 "Réponds uniquement en JSON : {{\"evidence\": \"...\"}}."),
    "unanswerable": ("Tu écris des questions d'évaluation. Écris UNE question réaliste qu'un étudiant poserait, {lang}, sur le programme « {prog} » de l'{inst} (le nom {inst} doit apparaître en lettres latines), "
                     "portant sur ce sujet précis : {facet}. Réponds uniquement en JSON : {{\"question\": \"...\"}}."),
    "wrong_institution": ("Tu écris des questions d'évaluation. Écris UNE question réaliste qu'un étudiant poserait, {lang}, pour savoir {aspect} de la formation « {prog} » "
                          "mais en la situant (à tort) à l'{target} : le nom {target} doit apparaître en lettres latines, le nom du programme doit rester reconnaissable. "
                          "Réponds uniquement en JSON : {{\"question\": \"...\"}}."),
}
ASPECTS = ["les conditions d'admission", "la durée des études", "les frais de scolarité", "les débouchés", "le contenu du programme"]
# sujets que l'on veut ABSENTS de tout le corpus ; gardés seulement si la recherche de mots-clés ne trouve rien (vérifié ci-dessous)
FACETS = {"salaire moyen à la sortie": r"salaire|remuneration|salary", "taux d'insertion professionnelle": r"taux d.insertion|insertion rate|employability rate",
          "classement national de l'établissement": r"classement|ranking", "logement universitaire ou foyer": r"foyer|residence universitaire|hebergement|housing|dormitor",
          "restauration sur le campus": r"cantine|restaurant universitaire|cafeteria|canteen", "taux de réussite aux examens": r"taux de reussite|pass rate|success rate",
          "nombre d'étudiants par classe": r"par classe|effectif|class size", "réductions pour famille nombreuse": r"famille nombreuse|fratrie|large famil",
          "activités sportives et clubs": r"club|sport|association etudiante", "assurance santé de l'étudiant": r"assurance|health insurance", "horaires d'ouverture de la bibliothèque": r"biblioth|library"}
STOP_FR = set("le la les de des du quels quelle quel est et en pour un une sur que qui comment combien".split())
STOP_EN = set("the what is are of for which and to in a an does do how many much".split())
DERJA_M = ["شنوة", "شنية", "قداش", "كيفاش", "علاش", "نحب", "باش", "متاع", "فما", "برشا", "توا", "وقتاش", "وينو", "موش", "ياسر", "نجم", "عندكم", "فمة"]
ARZ_M = ["chnou", "chnia", "chnowa", "kifech", "kifeh", "mta3", "mte3", "barcha", "nheb", "n7eb", "na9ra", "9addeh", "3andi", "3andkom", "fama", "wa9t", "win ", "ya3ni", "behi", "lazem", "bech", " el ", " fil ", " w "]
MAP = list(csv.DictReader((VI.parent / "comparison" / "mapping-final.csv").open(encoding="utf-8-sig"), delimiter=";"))
LIVE = {r["url_page"]: r["classement"] for r in csv.DictReader((VI / "verification-site-en-direct.csv").open(encoding="utf-8-sig"), delimiter=";")}
EXCLUDED = {u for u, c in LIVE.items() if c in ("INCERTAIN", "AMBIGU_NON_RESOLU")}  # 7 uncertain + 3 ambiguous : diagnostic only
PAGES = [json.loads(line) for line in (HERE / "pages.jsonl").open(encoding="utf-8")]
BYURL = {p["url"]: p for p in PAGES}
FORM = {r["url"]: r["formation"] for r in MAP if r["formation"]}
INST = {"IIT": "IIT", "ISB": "ISB"}


def qstrings(o):
    if isinstance(o, dict):
        for k, v in o.items():
            if k in ("q", "question") and isinstance(v, str):
                yield v
            else:
                yield from qstrings(v)
    elif isinstance(o, list):
        for v in o:
            yield from qstrings(v)


DEV = [q for f in (VI.parents[3] / "apps" / "backend" / "scripts" / "rag_eval" / "questions_dev_official.json", VI.parent / "comparison" / "questions_hierarchy_dev.json")
       for q in qstrings(json.loads(f.read_text("utf-8")))]
DEVG = [grams(q) for q in DEV]


def llm(prompt: str, seed: int, temp: float = 0.7) -> dict:
    body = json.dumps({"model": MODEL, "messages": [{"role": "user", "content": prompt}], "stream": False, "think": False, "format": "json", "keep_alive": "30m",
                       "options": {"temperature": temp, "seed": seed, "num_ctx": 4096, "num_predict": 350}}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(f"{OLLAMA}/api/chat", body, {"Content-Type": "application/json"}), timeout=180) as r:
            m = json.load(r)["message"]["content"]
        return json.loads(m)
    except Exception:  # noqa: BLE001
        return {}


GENERIC = set("licence master mastere professionnel national nationale ingenieur cycle genie sfax tunisie international institute school business".split())
SHOTS = [("Quelle est la durée des études pour cette licence ?", "قداش تدوم القراية في الليصانس هاذي؟", "9addech todom el 9raya fil licence hedhi ?", "ما هي مدة الدراسة في هذه الإجازة؟"),
         ("Quels sont les débouchés après le mastère ?", "شنوة الخدمة اللي نلقاها بعد الماستر؟", "chnowa el khedma elli nlawej 3lih ba3d el master ?", "ما هي آفاق العمل بعد الماجستير؟"),
         ("Comment je peux m'inscrire à l'IIT ?", "كيفاش نعمل الإنسكريبسيون في IIT؟", "kifech na3mel l'inscription fil IIT ?", "كيف يمكنني التسجيل في IIT؟")]


def rewrite(q_fr: str, lang: str, seed: int) -> str:
    k = {"DERJA": 1, "ARABIZI": 2, "AR": 3}[lang]
    style = {"DERJA": "dialecte tunisien (derja) en écriture arabe", "AR": "arabe standard (écriture arabe)",
             "ARABIZI": "arabizi tunisien (lettres latines et chiffres 3, 7, 9, comme dans un SMS)"}[lang]
    ex = chr(10).join(f"FR : {t[0]}" + chr(10) + f"SORTIE : {t[k]}" for t in SHOTS)
    p = (f"Réécris la question en {style}, comme parle un étudiant tunisien. Garde les sigles IIT et ISB en lettres latines et les chiffres. "
         'Réponds uniquement en JSON : {"question": "..."}.' + chr(10) * 2 + "EXEMPLES :" + chr(10) + ex + chr(10) * 2 + f"FR : {q_fr}" + chr(10) + "SORTIE :")
    return str(llm(p, seed + 13, 0.3).get("question", "")).strip()


def lang_ok(q: str, lang: str) -> bool:
    ar = len(re.findall(r"[\u0600-\u06ff]", q)) / max(1, len(re.sub(r"\W", "", q)))
    w = set(words(q))
    if lang == "AR":
        return ar > 0.6 and sum(m in q for m in DERJA_M) < 2
    if lang == "DERJA":
        return ar > 0.6 and any(m in q for m in DERJA_M)
    if ar > 0.1:
        return False
    if lang == "ARABIZI":
        return bool(re.search(r"[a-z][2379][a-z]|\b[2379][a-z]|[a-z][2379]\b", q.lower())) or sum(m in " " + q.lower() + " " for m in ARZ_M) >= 2
    fr, en = len(w & STOP_FR), len(w & STOP_EN)
    return fr > en if lang == "FR" else en > fr


def chunk_of(p: dict, rnd: random.Random) -> str:
    lines, out, cur = p["text"].split("\n"), [], ""
    for ln in lines:
        if len(cur) + len(ln) > 1800:
            out.append(cur)
            cur = ""
        cur += ln + "\n"
    out.append(cur)
    good = [c for c in out if len(c) >= 350]
    return (rnd.choice(good) if good else max(out, key=len)).strip()


def pages_with(span: str) -> list[str]:
    a = alnum(span)
    return [p["url"] for p in PAGES if p["http"] == 200 and a in alnum(p["text"]) and a in alnum(p["db_text"])]


def title_copy(q: str, title: str) -> bool:
    t, qq = words(title), words(q)
    return any(qq[i:i + 4] == t[j:j + 4] for i in range(len(qq) - 3) for j in range(len(t) - 3))


def check_text(q: str, seen: list[tuple[str, Counter]]) -> str:
    if not 15 <= len(q) <= 240:
        return "longueur"
    g = grams(q)
    if max((cosine(g, d) for d in DEVG), default=0) >= 0.75:
        return "fuite_developpement"
    if max((cosine(g, s) for _, s in seen), default=0) >= 0.75:
        return "doublon"
    return ""


def absent_facets() -> dict[str, str]:
    allt = [alnum_free(p["text"] + " " + p["db_text"]) for p in PAGES]
    return {f: rx for f, rx in FACETS.items() if not any(re.search(rx, t) for t in allt)}


def alnum_free(s: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", s.lower()) if not unicodedata.combining(c))


def main() -> None:
    rnd = random.Random(BASE)
    prog = [u for u in FORM if u in BYURL and u not in EXCLUDED and BYURL[u]["http"] == 200]
    pool = [p for p in PAGES if p["http"] == 200 and ((p["url"] in EXCLUDED) if DRAW == "D" else (p["url"] not in EXCLUDED)) and len(p["text"]) >= 400 and p["db_text"]]
    facets = absent_facets()
    slots = []
    for typ, q in QUOTA.items():
        for lang, n in q.items():
            slots += [{"type": typ, "lang": lang} for _ in range(n)]
    rnd.shuffle(slots)
    ans = [s for s in slots if s["type"] == "answerable"]
    for s in rnd.sample(ans, int(FOLLOWUP_SHARE * len(ans))):
        s["followup"] = True
    existing = [json.loads(x) for x in (OUT / f"AUTO-IND-{DRAW}.jsonl").open(encoding="utf-8")] if FILL else []
    if FILL:
        have = Counter((x["type"], x["lang"]) for x in existing)
        slots = [{"type": t, "lang": lg} for t, q in QUOTA.items() for lg, n in q.items() for _ in range(max(0, n - have[(t, lg)]))]
        na = sum(x["type"] == "answerable" for x in slots)
        for s in rnd.sample([x for x in slots if x["type"] == "answerable"], int(FOLLOWUP_SHARE * na)):
            s["followup"] = True
    if LIMIT:
        slots = slots[:LIMIT]
    seen = [("dev", g) for g in []]
    if DRAW in ("B", "D") and (OUT / "AUTO-IND-A.jsonl").exists():
        seen = [(r["id"], grams(r["question"])) for f in ("A", "B") if (OUT / f"AUTO-IND-{f}.jsonl").exists() for r in map(json.loads, (OUT / f"AUTO-IND-{f}.jsonl").open(encoding="utf-8"))]
        spansA = {alnum(r.get("evidence", "")) for r in map(json.loads, (OUT / "AUTO-IND-A.jsonl").open(encoding="utf-8")) if r.get("evidence")}
    else:
        spansA = set()
    seen += [(x["id"], grams(x["question"])) for x in existing]
    ok, rej = list(existing), []
    t0 = time.time()
    for i, s in enumerate(slots, 1):
        done = None
        for att in range(MAX_ATTEMPTS):
            seed = BASE * 100000 + (OFFSET if FILL else 0) * 100 + i * 100 + att
            rr = random.Random(seed)
            it = {"id": f"{DRAW}{max([int(x['id'][1:]) for x in ok] + [0]) + 1:03d}", "draw": DRAW, "type": s["type"], "lang": s["lang"], "origin": "IA", "model": MODEL, "prompt_version": PROMPT_VERSION, "seed": seed,
                  "synthetic_dialect": s["lang"] in ("DERJA", "ARABIZI"), "history": [], **({"stratum": "diagnostic_incertain"} if DRAW == "D" else {})}
            reason = ""
            gl = "FR" if s["lang"] in ("DERJA", "ARABIZI", "AR") else s["lang"]  # dialects: FR base question first, then few-shot rewrite
            if s["type"] in ("answerable",):
                follow = s.get("followup", False)
                url = rr.choice(prog if follow else [p["url"] for p in pool])
                p = BYURL[url]
                ch = chunk_of(p, rr)
                if follow:
                    pr = PROMPTS["followup"].format(prog=FORM[url], inst=p["institution"], lang=LANGS[gl], chunk=ch)
                    it["history"] = [{"role": "user", "content": f"Parlez-moi de {FORM[url]}."}, {"role": "assistant", "content": f"L'{p['institution']} propose : {FORM[url]}."}]
                else:
                    pr = PROMPTS["answerable"].format(lang=LANGS[gl], inst=p["institution"], title=p["title"], chunk=ch)
                o = llm(pr, seed)
                q, ev = str(o.get("question", "")).strip(), str(o.get("evidence", "")).strip()
                it |= {"question": q, "evidence": ev, "source_page": url, "followup": follow}
                if not q or not ev:
                    reason = "json_invalide"
                elif not lang_ok(q, gl):
                    reason = "langue_incorrecte"
                elif not 25 <= len(ev) <= 320 or alnum(ev) not in alnum(ch):
                    reason = "preuve_non_litterale_dans_extrait"
                elif follow and any(t in words(q) for t in words(FORM[url]) if len(t) > 4):
                    reason = "suivi_nomme_le_programme"
                elif gl in ("FR", "EN") and title_copy(q, p["title"]):
                    reason = "titre_recopie"
                elif cosine(grams(q), grams(ev)) >= 0.7:
                    reason = "question_recopie_la_preuve"
                elif not follow and not (re.search(r"(IIT|ISB)", q) or (gl in ("FR", "EN") and any(t in words(q) for t in words(p["title"]) if len(t) > 4 and t not in GENERIC))):
                    reason = "question_sans_reference"
                else:
                    ev2 = str(llm(PROMPTS["evidence"].format(chunk=ch, q=q), seed + 7, 0.0).get("evidence", "")).strip()
                    a1, a2 = alnum(ev), alnum(ev2)
                    if not ev2 or a2 not in alnum(ch):
                        reason = "passe2_sans_preuve_litterale"
                    elif not (a1 in a2 or a2 in a1 or len(set(words(ev)) & set(words(ev2))) / max(1, len(set(words(ev)))) >= 0.6):
                        reason = "passe2_preuve_differente"
                    else:
                        pg = pages_with(ev)
                        it["evidence_pass2"] = ev2
                        if url not in pg:
                            reason = "preuve_absente_du_texte_indexe"
                        elif DRAW != "D" and any(x in EXCLUDED for x in pg):
                            reason = "page_exclue_dans_pages_attendues"  # hard rejection for the primary dataset
                        elif len(pg) > 3:
                            reason = "preuve_non_discriminante"
                        elif alnum(ev) in spansA:
                            reason = "meme_fait_que_tirage_A"
                        else:
                            it["expected_urls"], it["expected_slugs"], it["multi_source"] = pg, [slug(x) for x in pg], len(pg) > 1
                            it["has_excluded_page"] = any(x in EXCLUDED for x in pg)
                            reason = check_text(q, seen)
            elif s["type"] == "unanswerable":
                url = rr.choice(prog)
                p = BYURL[url]
                f = rr.choice(sorted(facets))
                q = str(llm(PROMPTS["unanswerable"].format(lang=LANGS[gl], prog=FORM[url], inst=p["institution"], facet=f), seed).get("question", "")).strip()
                it |= {"question": q, "context_page": url, "facet": f, "facet_absence_pattern": facets[f], "expected": "refusal_no_evidence"}
                reason = "json_invalide" if not q else "langue_incorrecte" if not lang_ok(q, gl) else "institution_absente" if p["institution"] not in q else check_text(q, seen)
            else:
                url = rr.choice(prog)
                p = BYURL[url]
                target = "ISB" if p["institution"] == "IIT" else "IIT"
                core = {w for w in words(FORM[url]) if len(w) > 3} - set("licence master mastere professionnel national nationale ingenieur cycle genie".split())
                other = [x for x in PAGES if x["institution"] == target and x["http"] == 200]
                clash = any(core and core <= set(words(x["title"] + " " + x["text"])) for x in other)
                asp = rr.choice(ASPECTS)
                q = str(llm(PROMPTS["wrong_institution"].format(lang=LANGS[gl], aspect=asp, prog=FORM[url], target=target), seed).get("question", "")).strip()
                it |= {"question": q, "true_institution": p["institution"], "named_institution": target, "programme": FORM[url], "programme_page": url, "aspect": asp, "expected": "not_offered_at_named_institution"}
                reason = ("json_invalide" if not q else "programme_existe_aussi_ailleurs" if clash or not core else "langue_incorrecte" if not lang_ok(q, gl)
                          else "institution_absente" if target not in q else check_text(q, seen))
            if not reason and gl != s["lang"]:
                it["question_fr"] = it["question"]
                fin = rewrite(it["question"], s["lang"], seed)
                it["question"] = fin
                reason = ("reecriture_invalide" if not fin or not lang_ok(fin, s["lang"]) or any(a in it["question_fr"] and a not in fin for a in ("IIT", "ISB"))
                          else check_text(fin, seen))
            if reason:
                rej.append({"slot": i, "attempt": att, "reason": reason, "type": s["type"], "lang": s["lang"], "question": it.get("question", ""), "seed": seed})
                continue
            done = it
            break
        if done:
            ok.append(done)
            seen.append((done["id"], grams(done["question"])))
        if i % 10 == 0:
            print(f"{DRAW} slot {i}/{len(slots)} acceptées {len(ok)} rejets {len(rej)} {time.time() - t0:.0f}s", flush=True)
    stem = DRAW if not LIMIT else f"{DRAW}-essai{LIMIT}"
    with (OUT / f"AUTO-IND-{stem}.jsonl").open("w", encoding="utf-8") as f:
        for r in ok:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with (OUT / f"rejets-{stem}{('-fill' if OFFSET == 5000 else f'-fill{OFFSET}') if FILL else ''}.jsonl").open("w", encoding="utf-8") as f:
        for r in rej:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    c = Counter(r["reason"] for r in rej)
    print(f"DONE {DRAW} slots {len(slots)} acceptées {len(ok)} rejets {len(rej)} {dict(c)}")
    print("absent facets:", sorted(facets))


if __name__ == "__main__":
    main()
