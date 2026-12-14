"""AUTO-IND analysis, predefined BEFORE any benchmark. Reuses report.score/summarise and paired_bootstrap (frozen code, imported).
Frozen criteria 1-6 of CRITERES-COMPARAISON.md are applied exactly as report.py does; the only additions are the
plan's §5 rules (holds in draw A and in draw B, and in the sensitivity scope) and the written noise condition of criterion 1.

    cd apps/backend
    .venv/Scripts/python.exe ../../docs/evidence/rag/validation-independante/auto-ind/auto_ind_analysis.py --results DIR
    ... auto_ind_analysis.py --selftest        # SYNTHETIC results only, temp dir, no DB, no model
Inputs: DIR/{B0-<draw>-r1, B0-<draw>-r2, HSA-<draw>-prob, HSA-<draw>-strict}.json for draw A and B. Outputs: AUTO-IND-RESULTATS.md/.json in DIR.
Labels: [AUTO] deterministic metrics only; questions origin IA; DERJA/ARABIZI synthetic; no factual-accuracy score is invented.
"""
import argparse
import json
import statistics
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "comparison"))
sys.path.insert(0, str(HERE.parents[4] / "apps" / "backend"))
import report as fr  # noqa: E402  frozen report.py, imported (score, summarise, published)
from scripts.rag_eval.retrieval_metrics import paired_bootstrap  # noqa: E402

RUNS = {"B0-r1": ("B0", "r1"), "B0-r2": ("B0", "r2"), "HSA-prob": ("HSA", "prob"), "HSA-strict": ("HSA", "strict")}
CANDIDATE, SENS_VARIANT = "HSA-prob", "HSA-strict"  # candidate = H+S (a) +probables v2 ; strict = informative sensitivity (no probable pages)
GAIN_MIN, LANG_LOSS, CIT_MARGIN, P95_MARGIN, GPU_MARGIN = 0.03, 0.03, 0.02, 0.3, 300  # frozen thresholds (report.py / CRITERES)


def load_runs(d: Path, draw: str) -> dict:
    return {n: json.loads((d / f"{a}-{draw}-{t}.json").read_text("utf-8")) for n, (a, t) in RUNS.items()}


def criteria(rows: dict, meta: dict) -> dict:
    """rows: arm -> scored rows of ONE scope (same ids). Returns per-arm criteria results for the candidate and the strict variant."""
    b0 = {r["id"]: r for r in rows["B0-r1"]}
    base = fr.summarise(rows["B0-r1"])
    noise = None
    ids0 = [r["id"] for r in rows["B0-r2"] if r["known"]]
    d2 = {r["id"]: r for r in rows["B0-r2"]}
    if ids0:
        noise = paired_bootstrap([d2[i]["mrr"] for i in ids0], [b0[i]["mrr"] for i in ids0])
    out = {}
    for a in (CANDIDATE, SENS_VARIANT):
        ids = [r["id"] for r in rows[a] if r["known"]]
        d = {r["id"]: r for r in rows[a]}
        m = paired_bootstrap([d[i]["mrr"] for i in ids], [b0[i]["mrr"] for i in ids])
        h = paired_bootstrap([d[i]["hit@3"] for i in ids], [b0[i]["hit@3"] for i in ids])
        s = fr.summarise(rows[a])
        lang_loss = []
        for g in sorted({r["lang"] for r in b0.values()}):
            x = [r["hit@3"] for r in rows[a] if r["lang"] == g and r["known"]]
            y = [r["hit@3"] for r in rows["B0-r1"] if r["lang"] == g and r["known"]]
            if x and statistics.mean(y) - statistics.mean(x) > LANG_LOSS:
                lang_loss.append(g)
        c = {
            "1_gain_MRR_Hit3": m[1] >= 0 and h[1] >= 0 and m[0] >= GAIN_MIN,
            "1b_bruit_B0_inferieur_au_gain": noise is not None and abs(noise[0]) < m[0],
            "2_mauvais_etab": s["wrong_school_answered"] <= base["wrong_school_answered"],
            "3_sans_page": s["unanswerable_answered"] <= base["unanswerable_answered"],
            "4_citations": (s["cites_gold_rate"] or 0) >= (base["cites_gold_rate"] or 0) - CIT_MARGIN,
            "5_langues": not lang_loss,
            "6_latence_gpu": s["p95"] <= base["p95"] + P95_MARGIN and meta[a].get("gpu_peak_mib", 0) <= meta["B0-r1"].get("gpu_peak_mib", 0) + GPU_MARGIN,
        }
        out[a] = dict(summary=s, dMRR=m, dHit3=h, n_paired=len(ids), criteria=c, all_ok=all(c.values()), lang_loss=lang_loss)
    return dict(base=base, noise=noise, arms=out)


def analyse(runs_by_draw: dict, pub: set[str], exclusion: set[str]) -> dict:
    scored = {dr: {n: [fr.score(r, pub) for r in d["rows"]] for n, d in runs.items()} for dr, runs in runs_by_draw.items()}
    meta = {dr: {n: d["meta"] for n, d in runs.items()} for dr, runs in runs_by_draw.items()}
    complete = all(len(s) == len(scored[dr]["B0-r1"]) and not meta[dr][n].get("stopped_low_ram") for dr in scored for n, s in scored[dr].items())
    scopes = {"A": lambda dr, r: dr == "A", "B": lambda dr, r: dr == "B", "A+B": lambda dr, r: True,
              "A+B sans les 29 (sensibilité)": lambda dr, r: not (dr == "B" and r["id"] in exclusion)}
    res, tables = {}, {}
    for sc, keep in scopes.items():
        rows = {n: [r for dr in scored for r in scored[dr][n] if keep(dr, r)] for n in RUNS}
        mt = {n: {"gpu_peak_mib": max(meta[dr][n].get("gpu_peak_mib", 0) for dr in meta)} for n in RUNS}
        res[sc] = criteria(rows, mt)
        for key, kf in (("langue", lambda r: r["lang"]), ("catégorie", lambda r: r["cat"])):
            for n in RUNS:
                g = defaultdict(list)
                for r in rows[n]:
                    g[kf(r)].append(r)
                tables.setdefault(sc, {}).setdefault(key, {})[n] = {k: fr.summarise(v) for k, v in sorted(g.items())}
    gate = [res[sc]["arms"][CANDIDATE]["all_ok"] for sc in scopes]
    verdict = ("validé en évaluation automatisée (non humaine) : autorise shadow puis canari, pas un passage par défaut" if all(gate) and complete
               else "B0 conservé (au moins un critère figé manqué ou série incomplète)")
    return dict(complete=complete, verdict=verdict, scopes=res, tables=tables, resources={dr: {n: {k: meta[dr][n].get(k) for k in ("gpu_peak_mib", "ram_free_min_gib", "p50", "p95", "llm_calls")} for n in RUNS} for dr in meta},
                regle="verdict = critères 1-6 (+1b bruit) satisfaits par le candidat H+S(a) v2 +probables dans A, B, A+B et A+B sans les 29 ; la variante stricte est informative")


def render(r: dict) -> str:
    md = ["# AUTO-IND : résultats [AUTO] (questions d'origine IA, dialectes synthétiques)", "", f"**Verdict : {r['verdict']}**", "", f"Série complète : {r['complete']}. {r['regle']}.", ""]
    for sc, v in r["scopes"].items():
        md += [f"## Portée : {sc}", "", "| Bras | n appariées | ΔMRR [IC95] | ΔHit@3 [IC95] | " + " | ".join(v["arms"][CANDIDATE]["criteria"]) + " |", "|---|---|---|---|" + "---|" * 7]
        for a, x in v["arms"].items():
            md.append(f"| {a} | {x['n_paired']} | {x['dMRR'][0]:+.3f} [{x['dMRR'][1]:+.3f};{x['dMRR'][2]:+.3f}] | {x['dHit3'][0]:+.3f} [{x['dHit3'][1]:+.3f};{x['dHit3'][2]:+.3f}] | " + " | ".join("OK" if ok else "NON" for ok in x["criteria"].values()) + " |")
        n = v["noise"]
        md += ["", f"Bruit B0 contre B0 : ΔMRR {n[0]:+.3f} [{n[1]:+.3f};{n[2]:+.3f}]." if n else "Bruit B0 non mesurable.", ""]
        md += ["| Bras | MRR | Hit@3 | Refus à tort | Cite page attendue | Sans page répondu | Mauvais étab. répondu | p50 | p95 |", "|---|---|---|---|---|---|---|---|---|"]
        for a, s in [("B0-r1", v["base"])] + [(k, x["summary"]) for k, x in v["arms"].items()]:
            md.append(f"| {a} | {s['mrr']} | {s['hit@3']} | {s['false_refusals']} | {s['cites_gold_among_answered']} | {s['unanswerable_answered']}/{s['unanswerable']} | {s['wrong_school_answered']}/{s['wrong_school']} | {s['p50']} | {s['p95']} |")
        md.append("")
    for key in ("langue", "catégorie"):
        md += [f"## Par {key} (portée A+B ; DERJA/ARABIZI = synthétiques) : MRR / Hit@3 / refus à tort (n)", ""]
        t = r["tables"]["A+B"][key]
        groups = sorted({g for n in t for g in t[n]})
        md += ["| Bras | " + " | ".join(groups) + " |", "|---|" + "---|" * len(groups)]
        for n in t:
            md.append(f"| {n} | " + " | ".join(f"{t[n][g]['mrr']} / {t[n][g]['hit@3']} / {t[n][g]['false_refusals']} ({t[n][g]['answerable']})" if g in t[n] else "n/a" for g in groups) + " |")
        md.append("")
    md += ["## Ressources (VRAM, RAM libre, latence, appels LLM) par tirage", "", "| Tirage | Bras | GPU pic Mio | RAM libre min Gio | p50 s | p95 s | appels LLM |", "|---|---|---|---|---|---|---|"]
    md += [f"| {dr} | {n} | {m['gpu_peak_mib']} | {m['ram_free_min_gib']} | {m['p50']} | {m['p95']} | {m['llm_calls']} |" for dr, d in r["resources"].items() for n, m in d.items()]
    md += ["", "Notes de lecture (clarifications approuvées) :",
           "- Candidat principal : H+S (a) v2 `confirme,probable`. La variante `confirme` seul (HSA-strict) est **diagnostique uniquement** et ne compte pas dans le verdict.",
           "- La sensibilité « sans les 7 pages incertaines » du plan n'est **pas directement mesurable** sur AUTO-IND (aucune question n'a ces pages pour réponse attendue, elles sont exclues du jeu principal) ; la variante stricte est rapportée à part, sans prétendre l'avoir évaluée.",
           "- Critères figés 2 et 3 inchangés : ils se **recouvrent** pour les erreurs de mauvais établissement, car les questions `wrong_school` comptent aussi parmi les questions sans page attendue ; une telle erreur fait donc échouer les deux critères.",
           "- Variabilité B0 : écart B0 r1 contre B0 r2 (bruit) rapporté pour chaque portée ; critère 1b = bruit inférieur au gain.", "", "Limites : jeu généré par IA (4 G de paramètres), 29 questions de B à faits équivalents à A (voir sensibilité), exactitude factuelle non mesurée, même modèle génère et répond."]
    return "\n".join(md) + "\n"


def synthetic(items: list[dict], mode: str, variant: str) -> dict:
    """Deterministic synthetic result rows from the real AUTO-IND items. mode: r1|r2|cand ; variant: good|bad_school."""
    rows = []
    for k, it in enumerate(items):
        ans = it["expect"] == "answer"
        filler = [f"x{k}_{j}" for j in range(5)]
        if ans:
            pos = (1 if mode == "cand" else (1, 2, 4)[k % 3]) if not (mode == "r2" and k % 40 == 0) else 5
            ranked = filler[: pos - 1] + [it["gold"][0]] + filler[pos - 1 :]
            status, cited = "answered", [it["gold"][0]] if k % 7 else filler[:1]
        else:
            ranked, cited = filler, []
            status = "answered" if variant == "bad_school" and mode == "cand" and it["cat"] == "wrong_school" and k % 5 == 0 else "refused"
        rows.append(dict(it, arm=mode, status=status, guard="", ranked=ranked, cited=cited, seconds=3.0 + (k % 5) * 0.2, llm_calls=0, mode="x", nodes=[], retried=False, answer=""))
    return dict(meta=dict(gpu_peak_mib=5400, ram_free_min_gib=3.0, p50=3.4, p95=3.8, llm_calls=0), rows=rows)


def selftest() -> None:
    import auto_ind_bench as ab  # noqa: E402  adapter (item loader)
    exclusion = set(json.loads((HERE / "SENSIBILITE-exclusion-faits-equivalents.json").read_text("utf-8"))["ids_exclus_B"])
    for variant, expect_go in (("good", True), ("bad_school", False)):
        with tempfile.TemporaryDirectory() as td:
            by_draw, pub = {}, set()
            for dr in "AB":
                items = ab.load(dr)
                pub |= {g for i in items for g in i["gold"]}
                by_draw[dr] = {"B0-r1": synthetic(items, "r1", variant), "B0-r2": synthetic(items, "r2", variant),
                               "HSA-prob": synthetic(items, "cand", variant), "HSA-strict": synthetic(items, "cand", variant)}
            res = analyse(by_draw, pub, exclusion)
            (Path(td) / "AUTO-IND-RESULTATS.md").write_text(render(res), "utf-8")
            go = res["verdict"].startswith("validé")
            sens_n = sum(1 for r in by_draw["B"]["B0-r1"]["rows"] if r["id"] in exclusion)
            c = res["scopes"]["A+B"]["arms"][CANDIDATE]
            print(f"[selftest {variant}] verdict={'GO-auto' if go else 'B0 conservé'} attendu={'GO-auto' if expect_go else 'B0 conservé'} | exclus dans B={sens_n} | "
                  f"n appariées A+B={c['n_paired']} sans-29={res['scopes']['A+B sans les 29 (sensibilité)']['arms'][CANDIDATE]['n_paired']} | ΔMRR={c['dMRR'][0]:+.3f} | critères KO={[k for k, v in c['criteria'].items() if not v]}")
            assert go == expect_go and sens_n == 29
    print("[selftest] OK : données SYNTHÉTIQUES uniquement, aucune réponse réelle B0/H+S, aucune écriture dans results/")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", type=Path)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest()
    else:
        ex = set(json.loads((HERE / "SENSIBILITE-exclusion-faits-equivalents.json").read_text("utf-8"))["ids_exclus_B"])
        res = analyse({d: load_runs(a.results, d) for d in "AB"}, fr.published(), ex)
        (a.results / "AUTO-IND-RESULTATS.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=list), "utf-8")
        (a.results / "AUTO-IND-RESULTATS.md").write_text(render(res), "utf-8")
        print(res["verdict"])
