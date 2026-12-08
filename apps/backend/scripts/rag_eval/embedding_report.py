# ruff: noqa: E501
"""Tables, intervals and charts from bench/results/embeddings/*.json (no database, no model).

Run with a Python that has matplotlib: python -m scripts.rag_eval.embedding_report
"""

import json
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from scripts.rag_eval.retrieval_metrics import bootstrap_ci, paired_bootstrap  # noqa: E402

OUT = Path("bench/results/embeddings")
BASE = "bge-m3"
METRICS = [
    "mrr",
    "ndcg@5",
    "ndcg@10",
    *[f"{x}@{k}" for x in ("hit", "recall", "precision") for k in (1, 3, 5, 10)],
]
SPLITS = ["dev", "heldout", "followup", "codeswitch"]


def load(split: str) -> dict:
    out = {}
    for path in sorted(OUT.glob(f"*-{split}.json")):
        if "threshold" in path.name:
            continue
        data = json.loads(path.read_text("utf-8"))
        out[data["summary"]["model"]] = data
    return out


def per_question(data: dict, metric: str) -> tuple[list[str], list[str], list[float]]:
    """Mean over repetitions for each answerable question: (ids, languages, values)."""
    runs = [[r for r in run["records"] if r["answerable"]] for run in data["runs"]]
    ids = [r["id"] for r in runs[0]]
    langs = [r["lang"] for r in runs[0]]
    return ids, langs, [statistics.fmean(run[i][metric] for run in runs) for i in range(len(ids))]


def fmt(values: list[float]) -> str:
    low, high = bootstrap_ci(values)
    return f"{statistics.fmean(values):.3f} ({low:.3f}-{high:.3f})"


def section(split: str, models: dict) -> tuple[list[str], dict]:
    lines = [f"\n## {split}\n"]
    s0 = next(iter(models.values()))["summary"]
    lines.append(
        f"{s0['n_answerable']} questions avec réponse, {s0['n_unanswerable']} sans, "
        f"{s0['reps']} répétitions ; moyenne (IC 95 % bootstrap sur les questions).\n"
    )
    names = list(models)
    lines += ["| Métrique | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for m in METRICS:
        row = [fmt(per_question(models[n], m)[2]) for n in names]
        lines.append(f"| {m} | " + " | ".join(row) + " |")
    langs = sorted(set(per_question(models[names[0]], "mrr")[1]))
    for metric in ("hit@5", "mrr"):
        lines += [f"\n**{metric} par langue**\n", "| Modèle | " + " | ".join(langs) + " | n |"]
        lines.append("|---|" + "---|" * (len(langs) + 1))
        for n in names:
            _, ls, v = per_question(models[n], metric)
            cells = [
                f"{statistics.fmean(x for x, lg in zip(v, ls, strict=True) if lg == g):.2f}"
                for g in langs
            ]
            lines.append(
                f"| {n} | "
                + " | ".join(cells)
                + f" | {' / '.join(str(ls.count(g)) for g in langs)} |"
            )
    if BASE in models:
        lines += [
            f"\n**Écart apparié contre {BASE}** (IC 95 %)\n",
            "| Modèle | ΔMRR | ΔRecall@5 | ΔHit@5 |",
            "|---|---|---|---|",
        ]
        for n in names:
            if n == BASE:
                continue
            cells = []
            for metric in ("mrr", "recall@5", "hit@5"):
                d, lo, hi = paired_bootstrap(
                    per_question(models[n], metric)[2], per_question(models[BASE], metric)[2]
                )
                cells.append(f"{d:+.3f} ({lo:+.3f}, {hi:+.3f})")
            lines.append(f"| {n} | " + " | ".join(cells) + " |")
    lines += [
        "\n**Seuil et rejet des questions sans réponse**\n",
        "| Modèle | seuil (dev) | rétention dev | rejet dev | rétention appliquée | rejet appliqué |",
        "|---|---|---|---|---|---|",
    ]
    for n in names:
        t = models[n]["summary"]["threshold"]
        a = t.get("applied") or {}
        f = lambda x: "-" if x is None else f"{x:.0%}"  # noqa: E731
        lines.append(
            f"| {n} | {t['threshold']:.3f} | {f(t['retention'])} | {f(t['rejection'])} | {f(a.get('retention'))} | {f(a.get('rejection'))} |"
        )
    lines += [
        "\n**Performance et matériel**\n",
        "| Modèle | dim | fragments | indexation s | requête p50/p95 ms | recherche p50 ms | VRAM Ollama Mio | delta nvidia-smi Mio (bruité) | RAM conteneur Mio | classement identique entre répétitions |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for n in names:
        s = models[n]["summary"]
        lines.append(
            f"| {n} | {s['dimension']} | {s['fragments']} | {s['index_s']:.1f} | {s['embed_ms_p50']:.0f}/{s['embed_ms_p95']:.0f} | {s['search_ms_p50']:.1f} | {s['ollama_vram_mib']:.0f} | {s['vram_delta_mib']} | {s['container_ram_mib']:.0f} | {s['identical_rankings_across_reps']} |"
        )
    return lines, {"langs": langs, "names": names}


def charts(split: str, models: dict, meta: dict) -> None:
    names, langs = meta["names"], meta["langs"]
    fig, ax = plt.subplots(figsize=(7, 3.6))
    width = 0.8 / len(names)
    for i, n in enumerate(names):
        for j, metric in enumerate(("mrr", "hit@5", "recall@5")):
            v = per_question(models[n], metric)[2]
            lo, hi = bootstrap_ci(v)
            m = statistics.fmean(v)
            ax.bar(
                j + i * width,
                m,
                width,
                yerr=[[m - lo], [hi - m]],
                capsize=2,
                color=f"C{i}",
                label=n if j == 0 else None,
            )
    ax.set_xticks(
        [j + width * (len(names) - 1) / 2 for j in range(3)], ["MRR", "Hit@5", "Recall@5"]
    )
    ax.set_ylim(0, 1.05)
    ax.set_title(f"{split} : qualité de recherche (IC 95 %)")
    ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(OUT / f"emb-quality-{split}.png", dpi=130)
    plt.close(fig)
    grid = [
        [
            statistics.fmean(
                x
                for x, lg in zip(
                    per_question(models[n], "mrr")[2],
                    per_question(models[n], "mrr")[1],
                    strict=True,
                )
                if lg == g
            )
            for g in langs
        ]
        for n in names
    ]
    fig, ax = plt.subplots(figsize=(1.6 + 0.9 * len(langs), 0.8 + 0.5 * len(names)))
    im = ax.imshow(grid, vmin=0, vmax=1, cmap="viridis", aspect="auto")
    ax.set_xticks(range(len(langs)), langs, fontsize=7)
    ax.set_yticks(range(len(names)), names, fontsize=8)
    for i, row in enumerate(grid):
        for j, v in enumerate(row):
            ax.text(
                j,
                i,
                f"{v:.2f}",
                ha="center",
                va="center",
                color="white" if v < 0.6 else "black",
                fontsize=8,
            )
    fig.colorbar(im, ax=ax, label="MRR")
    ax.set_title(f"{split} : MRR par langue")
    fig.tight_layout()
    fig.savefig(OUT / f"emb-heatmap-{split}.png", dpi=130)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(5, 3.6))
    for n in names:
        s = models[n]["summary"]
        ax.scatter(
            s["embed_ms_p50"],
            statistics.fmean(per_question(models[n], "mrr")[2]),
            s=30 + s["vram_delta_mib"] / 20,
        )
        ax.annotate(
            n, (s["embed_ms_p50"], statistics.fmean(per_question(models[n], "mrr")[2])), fontsize=7
        )
    ax.set_xlabel("latence d'embedding de requête p50 (ms)")
    ax.set_ylabel("MRR")
    ax.set_title(f"{split} : qualité contre latence (taille = VRAM)")
    fig.tight_layout()
    fig.savefig(OUT / f"emb-latency-{split}.png", dpi=130)
    plt.close(fig)


def main() -> None:
    out = [
        "# Embeddings : benchmark de recherche seule\n",
        "Aucune étiquette humaine ; questions écrites par l'assistant ; corpus de 31 fragments (recherche facile, écarts faibles).\n",
    ]
    for split in SPLITS:
        models = load(split)
        if not models:
            continue
        lines, meta = section(split, models)
        out += lines
        charts(split, models, meta)
    (OUT / "EMBEDDINGS.md").write_text("\n".join(out), "utf-8")
    print("EMBEDDINGS.md écrit")


if __name__ == "__main__":
    main()
