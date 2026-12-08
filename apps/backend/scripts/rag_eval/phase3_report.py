# ruff: noqa: E501
"""Phase 3 report and charts from saved records (matplotlib; no retrieval, no inference).

python -m scripts.rag_eval.phase3_report
"""

import json
import shutil
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from scripts.rag_eval.retrieval_metrics import bootstrap_ci, paired_bootstrap

RAW = Path("bench/results/phase3")
DEST = Path(__file__).parent / "resultats-phase3-2026-12-07"
LANGS = ("FR", "EN", "AR", "DERJA", "ARABIZI", "MIX")
SETS = {"dev": "dev officiel", "locked": "verrouillé v3"}
BASE = "B0 production"


def values(recs: list, metric: str, lang: str | None = None) -> list:
    return [r[metric] for r in recs if r["answerable"] and (lang is None or r["lang"] == lang)]


def fmt(d: tuple) -> str:
    return f"{d[0]:+.3f} ({d[1]:+.3f}, {d[2]:+.3f})"


def heatmap(data: dict, metric: str, path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(13, 3.8))
    for ax, (split, label) in zip(axes, SETS.items(), strict=True):
        names = [n for n in data[split]["results"] if n != "figée"]
        grid = [
            [statistics.fmean(values(data[split]["results"][n], metric, lang)) for lang in LANGS]
            for n in names
        ]
        ax.imshow(grid, cmap="Blues", vmin=0, vmax=1, aspect="auto")
        ax.set_xticks(range(len(LANGS)), LANGS, fontsize=8)
        ax.set_yticks(range(len(names)), names, fontsize=8)
        ax.set_title(f"{metric.upper()} par langue, {label}", fontsize=10)
        for y, row in enumerate(grid):
            for x, v in enumerate(row):
                ax.text(
                    x,
                    y,
                    f"{v:.2f}",
                    ha="center",
                    va="center",
                    fontsize=8,
                    color="white" if v > 0.6 else "black",
                )
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def main() -> None:
    DEST.mkdir(exist_ok=True)
    data = {s: json.loads((RAW / f"results-{s}.json").read_text("utf-8")) for s in SETS}
    lat = json.loads((RAW / "latency.json").read_text("utf-8"))
    times = sorted(float(x) for x in (RAW / "rerank-times.txt").read_text().split())
    p95 = times[int(0.95 * len(times)) - 1]
    out = [
        "# Phase 3 : comparaison (2026-12-07)",
        "",
        "Pages officielles, 514 fragments, cosinus exact. IC bootstrap 95 %.",
        "",
    ]
    for split, label in SETS.items():
        res, dec = data[split]["results"], data[split]["decisions"]
        out += [
            f"## {label}",
            "",
            "| Niveau | MRR (IC) | Hit@1 | Hit@5 | écart sur le sous-ensemble visé | écart global |",
            "|---|---|---|---|---|---|",
        ]
        for name, recs in res.items():
            if name == "figée":
                continue
            lo, hi = bootstrap_ci(values(recs, "mrr"))[:2]
            d = dec.get(name)
            out.append(
                f"| {name} | {statistics.fmean(values(recs, 'mrr')):.3f} ({lo:.3f}-{hi:.3f}) | {statistics.fmean(values(recs, 'hit@1')):.3f} | {statistics.fmean(values(recs, 'hit@5')):.3f} | {fmt(d['target']) if d else ''} | {fmt(d['overall']) if d else ''} |"
            )
        out.append("")
    out += [
        "C1 : sous-ensemble = suivis ; C2 : DERJA, ARABIZI, MIX ; C3 : tout. Référence = niveau précédent adopté.",
        "",
    ]

    out += [
        "## Ablation de l'architecture gelée (B0 + C2) : retrait de C2",
        "",
        "| Jeu | sous-ensemble | contribution de C2 |",
        "|---|---|---|",
    ]
    for split, label in SETS.items():
        res = data[split]["results"]
        for lang in (None, *LANGS):
            out.append(
                f"| {label} | {lang or 'tout'} | {fmt(paired_bootstrap(values(res['C2 normalisation'], 'mrr', lang), values(res[BASE], 'mrr', lang)))} |"
            )

    freeze = json.loads((Path(__file__).parent / "phase3-freeze.json").read_text("utf-8"))
    rule = freeze["abstention_rule"]
    c4 = data["locked"]["decisions"]["C4 abstention"]
    out += [
        "",
        "## Abstention",
        "",
        f"Règle calibrée sur dev : meilleur score du reranker >= {rule['rr']:.2f} (le seuil de similarité n'ajoute rien).",
        "",
        "| Jeu | rétention | rejet |",
        "|---|---|---|",
        f"| dev (calibration) | {rule['retention']:.0%} | {rule['rejection']:.0%} |",
        f"| verrouillé v3 | {c4['retention']:.0%} | {c4['rejection']:.0%} |",
    ]
    for split, label in SETS.items():
        recs = data[split]["results"][BASE]
        pos, neg = [r for r in recs if r["answerable"]], [r for r in recs if not r["answerable"]]
        out.append(
            f"| production (similarité >= 0,30), {label} | {sum(r['sim'] >= 0.3 for r in pos) / len(pos):.0%} | {sum(r['sim'] < 0.3 for r in neg) / len(neg):.0%} |"
        )

    out += ["", "## Latence", "", "| Mesure | p50 | p95 | limite |", "|---|---|---|---|"]
    out.append(
        f"| rerank CPU, 10 passages entiers, 8 fils (n={len(times)}) | {statistics.median(times):.2f} s | {p95:.2f} s | 1,5 s |"
    )
    for chars, v in lat["rerank"].items():
        out.append(
            f"| rerank CPU, {chars} caractères, fils par défaut (n={v['n']}, arrêt anticipé) | {v['p50']:.2f} s | {v['p95']:.2f} s | 1,5 s |"
        )
    out.append(f"| embedding d'une question (C1, C2) | | {lat['embed_p95_ms']:.0f} ms | 300 ms |")
    out += [
        "",
        "![MRR](heatmap_mrr.png)",
        "",
        "![Hit@5](heatmap_hit5.png)",
        "",
        "![Écarts](deltas.png)",
        "",
        "![Latence](latence.png)",
    ]
    (DEST / "COMPARAISON.md").write_text("\n".join(out) + "\n", "utf-8")

    heatmap(data, "mrr", DEST / "heatmap_mrr.png")
    heatmap(data, "hit@5", DEST / "heatmap_hit5.png")

    names = ("C1 préfixe", "C2 normalisation", "C3 reranker")
    fig, ax = plt.subplots(figsize=(8, 3.5))
    for k, (split, label) in enumerate(SETS.items()):
        ds = [data[split]["decisions"][n]["target"] for n in names]
        ax.errorbar(
            [d[0] for d in ds],
            [i + (k - 0.5) * 0.25 for i in range(3)],
            xerr=[[d[0] - d[1] for d in ds], [d[2] - d[0] for d in ds]],
            fmt="o",
            capsize=3,
            color=("#2a6fb0", "#d9782d")[k],
            label=label,
        )
    ax.axvline(0, color="grey", linewidth=1)
    ax.set_yticks(range(3), names)
    ax.invert_yaxis()
    ax.set_title("Écart de MRR sur le sous-ensemble visé (IC 95 %)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(DEST / "deltas.png", dpi=130)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 3.8))
    ax.hist(times, bins=20, color="#2a6fb0")
    ax.axvline(1.5, color="#d9782d", linewidth=2, label="limite 1,5 s")
    ax.axvline(p95, color="grey", linestyle="--", label=f"p95 {p95:.2f} s")
    ax.set(
        xlabel="secondes pour 10 passages (CPU)",
        ylabel="requêtes",
        title="Latence du reranker",
        xlim=(0, None),
    )
    ax.legend()
    fig.tight_layout()
    fig.savefig(DEST / "latence.png", dpi=130)
    plt.close(fig)
    for f in ("results-dev.json", "results-locked.json", "latency.json", "rerank-times.txt"):
        shutil.copy(RAW / f, DEST / f)


if __name__ == "__main__":
    main()
