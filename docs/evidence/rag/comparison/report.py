"""Scores the saved runs, applies the FROZEN criteria mechanically, writes RESULTS.md, SVG charts and a
human-review sheet. Reads results/*.json and the read-only database (published pages).

    cd apps/backend && .venv/Scripts/python.exe ../../docs/evidence/rag/comparison/report.py
"""

import csv
import json
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[3] / "apps" / "backend"
sys.path.insert(0, str(BACKEND))

from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.models import Document  # noqa: E402
from app.models.documents import student_visible  # noqa: E402
from scripts.rag_eval.multilingual import retrieval_scores, slug  # noqa: E402
from scripts.rag_eval.retrieval_metrics import paired_bootstrap  # noqa: E402

RES = HERE / "results"
ARMS = ["B0-r1", "B0-r2", "H", "HSA", "HSB", "A", "HSA-probable", "HSA-v2", "HSB-v2", "HSA-probable-v2"]
LABEL = {"B0-r1": "B0", "B0-r2": "B0 (2e passage)", "H": "H", "HSA": "H+S (a) filtre", "HSB": "H+S (b) boost", "A": "A agentique", "HSA-probable": "H+S (a) +probables", "HSA-v2": "H+S (a) filtre v2", "HSB-v2": "H+S (b) boost v2", "HSA-probable-v2": "H+S (a) +probables v2"}


def load() -> dict[str, dict]:
    out = {}
    for arm in ARMS:
        f = RES / f"{arm}.json"
        if f.exists():
            out[arm] = json.loads(f.read_text("utf-8"))
    return out


def published() -> set[str]:
    s = get_settings()
    url = make_url(s.database_url)
    eng = create_engine(url.set(database=f"{url.database}_demo"), connect_args={"options": "-c default_transaction_read_only=on"})
    with Session(eng) as sess:
        return {slug(u) for u in sess.scalars(select(Document.source_uri).where(Document.source_type == "web_page", *student_visible()))}


def domain(page: str) -> str:
    return page.split("__")[0]


def score(row: dict, pub: set[str]) -> dict:
    gold = set(row["gold"]) & pub
    known = bool(gold)
    out = {"id": row["id"], "set": row["set"], "cat": row["cat"], "lang": row["lang"], "known": known,
           "answered": row["status"] == "answered", "seconds": row["seconds"]}
    if known:
        out.update(retrieval_scores(row["ranked"], gold))
        out["cited_gold"] = bool(set(row["cited"]) & set(row["gold"]))
    inst = row.get("institution")
    if inst:
        want = "iit.tn" if inst == "IIT" else "isb.tn"
        out["leak3"] = any(domain(p) != want for p in row["ranked"][:3])
    return out


def mean(xs):
    xs = list(xs)
    return round(statistics.mean(xs), 3) if xs else None


def summarise(rows: list[dict]) -> dict:
    known = [r for r in rows if r["known"]]
    unans = [r for r in rows if not r["known"]]
    ans_known = [r for r in known if r["answered"]]
    wrong = [r for r in rows if r["cat"] == "wrong_school"]
    secs = sorted(r["seconds"] for r in rows)
    return {
        "n": len(rows), "answerable": len(known), "mrr": mean(r["mrr"] for r in known), "hit@1": mean(r["hit@1"] for r in known),
        "hit@3": mean(r["hit@3"] for r in known), "hit@5": mean(r["hit@5"] for r in known),
        "false_refusals": sum(not r["answered"] for r in known),
        "cites_gold_among_answered": f"{sum(r['cited_gold'] for r in ans_known)}/{len(ans_known)}",
        "cites_gold_rate": round(sum(r["cited_gold"] for r in ans_known) / len(ans_known), 3) if ans_known else None,
        "unanswerable_answered": sum(r["answered"] for r in unans), "unanswerable": len(unans),
        "wrong_school_answered": sum(r["answered"] for r in wrong), "wrong_school": len(wrong),
        "leak3": f"{sum(r.get('leak3', False) for r in rows if 'leak3' in r)}/{sum('leak3' in r for r in rows)}",
        "p50": round(statistics.median(secs), 2), "p95": secs[int(0.95 * (len(secs) - 1))],
    }


def svg_bars(title, groups, series, path, vmax=None, fmt="{:.2f}", note=""):
    """Grouped bar chart. groups: x labels; series: {name: [values]}."""
    colors = ["#3b6fb6", "#2a7f62", "#b8860b", "#8a4fa0", "#b03030", "#5a5a5a", "#c76b29", "#17a2b8", "#7a9a01"]
    w, h, left, top = 900, 420, 60, 70
    vmax = vmax or max((v or 0) for vs in series.values() for v in vs) * 1.15 or 1
    gw = (w - left - 20) / len(groups)
    bw = gw * 0.8 / len(series)
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="Segoe UI, Arial, sans-serif" font-size="12">',
         f"<title>{title}</title>", f'<rect width="{w}" height="{h}" fill="#fff"/>',
         f'<text x="20" y="24" font-size="15" font-weight="600" fill="#111">{title}</text>']
    for i in range(5):
        y = top + (h - top - 60) * i / 4
        v = vmax * (1 - i / 4)
        o.append(f'<line x1="{left}" x2="{w - 10}" y1="{y:.0f}" y2="{y:.0f}" stroke="#e5e5e5"/><text x="{left - 6}" y="{y + 4:.0f}" text-anchor="end" fill="#555">{fmt.format(v)}</text>')
    for gi, g in enumerate(groups):
        x0 = left + gi * gw + gw * 0.1
        for si, (name, vs) in enumerate(series.items()):
            v = vs[gi] or 0
            bh = (h - top - 60) * v / vmax
            x = x0 + si * bw
            o.append(f'<rect x="{x:.1f}" y="{h - 60 - bh:.1f}" width="{bw - 2:.1f}" height="{bh:.1f}" fill="{colors[si % 9]}"/>')
            o.append(f'<text x="{x + bw / 2 - 1:.1f}" y="{h - 64 - bh:.1f}" text-anchor="middle" font-size="10" fill="#222">{fmt.format(v)}</text>')
        o.append(f'<text x="{left + gi * gw + gw / 2:.0f}" y="{h - 42}" text-anchor="middle" fill="#222">{g}</text>')
    for si, name in enumerate(series):
        o.append(f'<rect x="{left + (si % 4) * 190}" y="{h - 36 + (si // 4) * 16}" width="11" height="11" fill="{colors[si % 9]}"/><text x="{left + (si % 4) * 190 + 16}" y="{h - 26 + (si // 4) * 16}" fill="#222">{name}</text>')
    if note:
        o.append(f'<text x="{left}" y="{h - 4}" font-size="10" fill="#666">{note}</text>')
    o.append("</svg>")
    path.write_text("\n".join(o), "utf-8")


def main() -> None:
    runs, pub = load(), published()
    scored = {a: [score(r, pub) for r in d["rows"]] for a, d in runs.items()}
    full = {a: s for a, s in scored.items() if len(s) == len(scored.get("B0-r1", []))}
    summary = {a: summarise(s) for a, s in scored.items()}
    b0 = {r["id"]: r for r in scored["B0-r1"]}
    md = ["# Résultats : comparaison de développement B0 / H / H+S / A", "",
          "Développement uniquement. Jeux : 80 questions déjà exposées + 60 sondes écrites par l'assistant (non indépendantes). Aucune décision de production.", ""]
    partial = [a for a, d in runs.items() if d["meta"].get("stopped_low_ram") or len(d["rows"]) != len(scored["B0-r1"])]
    if partial:
        md += [f"**Séries incomplètes : {', '.join(partial)}** (arrêt mémoire ou interruption). Leurs chiffres ne sont pas comparables.", ""]
    md += ["## 1. Vue d'ensemble", "",
           "| Bras | Q avec réponse | MRR | Hit@1 | Hit@3 | Hit@5 | Refus à tort | Cite une page attendue | Sans page : répondu | Mauvais étab. : répondu | Fuite top-3 | p50 s | p95 s |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for a, s in summary.items():
        md.append(f"| {LABEL[a]} | {s['answerable']} | {s['mrr']} | {s['hit@1']} | {s['hit@3']} | {s['hit@5']} | {s['false_refusals']} | {s['cites_gold_among_answered']} | {s['unanswerable_answered']}/{s['unanswerable']} | {s['wrong_school_answered']}/{s['wrong_school']} | {s['leak3']} | {s['p50']} | {s['p95']} |")
    md += ["", "## 2. Écarts appariés contre B0 (questions avec réponse ; IC 95 % bootstrap)", "",
           "| Bras | ΔMRR [IC] | ΔHit@3 [IC] | Questions |", "|---|---|---|---|"]
    paired = {}
    for a in full:
        if a == "B0-r1":
            continue
        ids = [r["id"] for r in full[a] if r["known"] and r["id"] in b0]
        d = {r["id"]: r for r in full[a]}
        m = paired_bootstrap([d[i]["mrr"] for i in ids], [b0[i]["mrr"] for i in ids])
        h = paired_bootstrap([d[i]["hit@3"] for i in ids], [b0[i]["hit@3"] for i in ids])
        paired[a] = (m, h, len(ids))
        md.append(f"| {LABEL[a]}{' (bruit)' if a == 'B0-r2' else ''} | {m[0]:+.3f} [{m[1]:+.3f} ; {m[2]:+.3f}] | {h[0]:+.3f} [{h[1]:+.3f} ; {h[2]:+.3f}] | {len(ids)} |")
    cuts = [("Par jeu", lambda r: r["set"]), ("Par catégorie de sonde", lambda r: r["cat"] if r["set"] == "probe60" else "(dev80)"), ("Par langue", lambda r: r["lang"])]
    for title, key in cuts:
        groups = sorted({key(r) for r in b0.values()})
        md += ["", f"## {title} : MRR / Hit@3 / refus à tort (réponses attendues)", "", "| Bras | " + " | ".join(groups) + " |", "|---|" + "---|" * len(groups)]
        for a in full:
            cells = []
            for g in groups:
                rs = [r for r in full[a] if key(r) == g and r["known"]]
                cells.append(f"{mean(r['mrr'] for r in rs)} / {mean(r['hit@3'] for r in rs)} / {sum(not r['answered'] for r in rs)} (n={len(rs)})" if rs else "n/a")
            md.append(f"| {LABEL[a]} | " + " | ".join(cells) + " |")
    md += ["", "## 3. Modes de recherche (nombre de questions)", "", "| Bras | " + " | ".join(["scoped", "fallback-no-branch", "fallback-thin", "blocked", "boost", "lexical-institution", "production"]) + " | appels LLM | GPU pic Mio | RAM libre min Gio |", "|---|" + "---|" * 10]
    for a, d in runs.items():
        c = defaultdict(int)
        for r in d["rows"]:
            c[r["mode"]] += 1
        md.append(f"| {LABEL[a]} | " + " | ".join(str(c[k]) for k in ["scoped", "fallback-no-branch", "fallback-thin", "blocked", "boost", "lexical-institution", "production"]) + f" | {d['meta']['llm_calls']} | {d['meta'].get('gpu_peak_mib')} | {d['meta'].get('ram_free_min_gib')} |")

    # frozen criteria, applied mechanically
    base = summary["B0-r1"]
    noise = paired.get("B0-r2")
    md += ["", "## 4. Critères figés appliqués (CRITERES-COMPARAISON.md)", "",
           f"Bruit mesuré B0 contre B0 : ΔMRR {noise[0][0]:+.3f} [{noise[0][1]:+.3f} ; {noise[0][2]:+.3f}]." if noise else "Bruit B0 non mesuré.", "",
           "| Bras | 1 gain MRR/Hit@3 (IC ≥ 0 et ≥ +0,03) | 2 mauvais étab. | 3 sans page | 4 citations | 5 langues | 6 latence et GPU | Verdict |", "|---|---|---|---|---|---|---|---|"]
    verdict = {}
    for a in ["H", "HSA", "HSB", "A", "HSA-probable", "HSA-v2", "HSB-v2", "HSA-probable-v2"]:
        if a not in full or a not in paired:
            continue
        s, (m, h, _) = summary[a], paired[a][:3]
        lang_loss = []
        for g in {r["lang"] for r in b0.values()}:
            x = [r["hit@3"] for r in full[a] if r["lang"] == g and r["known"]]
            y = [r["hit@3"] for r in full["B0-r1"] if r["lang"] == g and r["known"]]
            if x and statistics.mean(y) - statistics.mean(x) > 0.03:
                lang_loss.append(g)
        c = {
            1: m[1] >= 0 and h[1] >= 0 and m[0] >= 0.03,
            2: s["wrong_school_answered"] <= base["wrong_school_answered"],
            3: s["unanswerable_answered"] <= base["unanswerable_answered"],
            4: (s["cites_gold_rate"] or 0) >= (base["cites_gold_rate"] or 0) - 0.02,
            5: not lang_loss,
            6: s["p95"] <= base["p95"] + (2.5 if a == "A" else 0.3) and (runs[a]["meta"].get("gpu_peak_mib", 0) <= runs["B0-r1"]["meta"].get("gpu_peak_mib", 0) + 300),
        }
        verdict[a] = all(c.values()) and a not in partial
        mark = lambda ok: "OK" if ok else "NON"  # noqa: E731
        md.append(f"| {LABEL[a]} | {mark(c[1])} | {mark(c[2])} | {mark(c[3])} | {mark(c[4])} | {mark(c[5])}{' (' + ','.join(lang_loss) + ')' if lang_loss else ''} | {mark(c[6])} | {'MÉRITE UNE VALIDATION INDÉPENDANTE' if verdict[a] else 'non retenu'} |")
    (HERE / "RESULTS.md").write_text("\n".join(md) + "\n", "utf-8")
    (HERE / "summary.json").write_text(json.dumps({"summary": summary, "verdict": verdict}, ensure_ascii=False, indent=1), "utf-8")

    names = [a for a in ["B0-r1", "H", "A", "HSA", "HSA-v2", "HSB-v2", "HSA-probable", "HSA-probable-v2"] if a in full]
    svg_bars("MRR et Hit@3 par bras (questions avec réponse)", ["MRR", "Hit@3"], {LABEL[a]: [summary[a]["mrr"], summary[a]["hit@3"]] for a in names}, HERE / "chart-retrieval.svg", vmax=1.0, note="Développement, jeux exposés ou écrits par l'assistant")
    svg_bars("Latence par question (s)", ["p50", "p95"], {LABEL[a]: [summary[a]["p50"], summary[a]["p95"]] for a in names}, HERE / "chart-latency.svg", fmt="{:.1f}")
    svg_bars("Réponses données à tort (moins = mieux)", ["Mauvais établissement (10)", "Sans page attendue"], {LABEL[a]: [summary[a]["wrong_school_answered"], summary[a]["unanswerable_answered"]] for a in names}, HERE / "chart-wrong.svg", fmt="{:.0f}")
    langs = sorted({r["lang"] for r in b0.values()})
    svg_bars("Hit@3 par langue", langs, {LABEL[a]: [mean(r["hit@3"] for r in full[a] if r["lang"] == g and r["known"]) for g in langs] for a in names}, HERE / "chart-languages.svg", vmax=1.0, note="Effectifs faibles en DERJA, AR, MIX : lecture indicative")

    rnd = random.Random(42)
    sample = []
    for a in ["B0-r1", "HSA-probable-v2" if "HSA-probable-v2" in runs else "HSA-probable"]:  # baseline and the closest candidate, same sample size
        pool = [r for r in runs[a]["rows"] if r["status"] == "answered"]
        sample += [dict(arm=LABEL[a], **{k: r[k] for k in ("id", "lang", "q", "answer", "cited")}) for r in rnd.sample(pool, min(15, len(pool)))]
    with (HERE / "relecture-humaine.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["arm", "id", "lang", "q", "answer", "cited", "human_exact", "human_citation_ok", "human_comment"], delimiter=";")
        w.writeheader()
        for r in sample:
            r["cited"] = " | ".join(r["cited"])
            w.writerow(r)
    print("\n".join(md[:30]))


if __name__ == "__main__":
    main()
