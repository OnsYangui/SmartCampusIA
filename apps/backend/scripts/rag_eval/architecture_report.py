# ruff: noqa: E501
"""Comparison report and charts from the saved raw records (no retrieval, no inference).

python -m scripts.rag_eval.architecture_report
"""

import json
import shutil
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from scripts.rag_eval.retrieval_metrics import paired_bootstrap

HERE = Path(__file__).parent
RAW = Path("bench/results/architecture")
DEST = HERE / "resultats-architecture-2026-12-07"
BASE, A3A = "A1 vecteur seul", "A3a rerank titre"
LANGS = ("FR", "EN", "AR", "DERJA", "ARABIZI", "MIX")
RULE_SIM = 0.391  # A6a, frozen on dev (coverage >= 0.0)
SETS = {"dev + suivis": "expanded-dev-followup", "verrouillé v2": "expanded-locked2"}
BLUE, ORANGE = "#2a6fb0", "#d9782d"


def load(tag: str) -> dict:
    return json.loads((RAW / f"raw-{tag}.json").read_text("utf-8"))


def answerable(recs: list) -> list:
    return [r for r in recs if r["answerable"]]


def delta(results: dict, name: str, ref: str, keep=lambda r: True) -> tuple:
    a = [r["mrr"] for r in answerable(results[name]) if keep(r)]
    b = [r["mrr"] for r in answerable(results[ref]) if keep(r)]
    return (*paired_bootstrap(a, b), len(a))


def fmt(d: tuple) -> str:
    return f"{d[0]:+.3f} ({d[1]:+.3f}, {d[2]:+.3f})"


def main() -> None:
    DEST.mkdir(exist_ok=True)
    data = {label: load(tag) for label, tag in SETS.items()}
    questions = json.loads((HERE / "questions_locked_v2.json").read_text("utf-8"))["questions"]
    meta = {q["id"]: q for q in questions}
    follow = {q["id"] for q in questions if q.get("history")}
    out = ["# Comparaison d'architectures RAG (2026-12-07)", ""]
    out += [
        "Corpus élargi : 115 documents, 514 fragments courants. Écarts appariés de MRR, IC bootstrap 95 %.",
        "",
    ]

    names = list(data["dev + suivis"])
    out += [
        "## Tous les composants contre A1",
        "",
        "| Variante | dev + suivis | verrouillé v2 |",
        "|---|---|---|",
    ]
    for n in names[1:]:
        cells = [
            fmt(delta(d, n, BASE)) if n in d else "non évalué (écarté sur dev)"
            for d in data.values()
        ]
        out.append(f"| {n} | {cells[0]} | {cells[1]} |")

    out += [
        "",
        "## Ablation de l'architecture figée (A1 + A3a)",
        "",
        "| Jeu | sous-ensemble | n | contribution de A3a |",
        "|---|---|---|---|",
    ]
    for label, d in data.items():
        subsets = [("tout", lambda r: True)]
        subsets += [(lang, lambda r, lang=lang: r["lang"] == lang) for lang in LANGS]
        if label == "verrouillé v2":
            subsets += [
                ("suivis", lambda r: r["id"] in follow),
                ("sans historique", lambda r: r["id"] not in follow),
            ]
        for sub, keep in subsets:
            if not any(keep(r) for r in answerable(d[BASE])):
                continue
            c = delta(d, A3A, BASE, keep)
            out.append(f"| {label} | {sub} | {c[3]} | {fmt(c)} |")
    llm = delta(data["dev + suivis"], "A3a+b titre puis rerank LLM", A3A)
    out += ["", f"Rerank LLM ajouté à A3a (dev + suivis) : {fmt(llm)}."]

    out += [
        "",
        "## Hit@5 des langues prioritaires (verrouillé v2)",
        "",
        "| Langue | n | A1 | A3a | historique mélange 0.3 (production) | historique préfixe |",
        "|---|---|---|---|---|---|",
    ]
    locked = data["verrouillé v2"]
    for lang in ("DERJA", "ARABIZI", "MIX"):
        row = [
            statistics.fmean(r["hit@5"] for r in answerable(locked[n]) if r["lang"] == lang)
            for n in (BASE, A3A, "A4 historique mélange 0.3", "A4 historique préfixe")
        ]
        n = sum(r["lang"] == lang for r in answerable(locked[BASE]))
        out.append(f"| {lang} | {n} | " + " | ".join(f"{v:.3f}" for v in row) + " |")

    title = json.loads((RAW / "title-latency.json").read_text("utf-8"))
    out += [
        "",
        "## Coût",
        "",
        f"- Embedding de 10 titres (bge-m3, non caché, {title['n']} essais) : p50 {title['p50_ms']:.0f} ms, p95 {title['p95_ms']:.0f} ms.",
        "- Qwen3.5:4b chargé : VRAM 5 752 Mio / 6 144, RAM Windows libre 4,6 Go ; chargement 26,5 s ; condensation à chaud médiane 0,79 s (max 1,19 s) ; suffisance environ 0,65 s par appel.",
    ]

    out += [
        "",
        "## Abstention (verrouillé v2, classement A3a, règles figées)",
        "",
        "| Règle | rétention | rejet | n |",
        "|---|---|---|---|",
    ]
    recs = locked[A3A]
    pos, neg = answerable(recs), [r for r in recs if not r["answerable"]]
    for label, t in (
        ("seuil de production 0,30", 0.30),
        ("seuil bge-m3 0,425", 0.425),
        (f"A6a (similarité >= {RULE_SIM})", RULE_SIM),
    ):
        out.append(
            f"| {label} | {sum(r['sim1'] >= t for r in pos) / len(pos):.0%} | {sum(r['sim1'] < t for r in neg) / len(neg):.0%} | {len(pos)}/{len(neg)} |"
        )
    kinds = sorted({str(meta[r["id"]].get("category")) for r in neg})
    out += [
        "",
        "Questions sans réponse par catégorie : "
        + ", ".join(
            f"{k} = {sum(str(meta[r['id']].get('category')) == k for r in neg)}" for k in kinds
        )
        + ".",
    ]
    dev_rows = [
        line
        for line in (RAW / "ABSTAIN-expanded-dev-followup.md").read_text("utf-8").splitlines()
        if line.startswith("| ")
    ]
    out += [
        "",
        "## Abstention (dev + suivis, dont suffisance LLM)",
        "",
        dev_rows[0],
        "|---|---|---|---|---|",
        *dev_rows[1:],
    ]
    out += ["", "![MRR](mrr.png)", "", "![Écarts](delta.png)", "", "![Abstention](abstention.png)"]
    (DEST / "COMPARAISON.md").write_text("\n".join(out) + "\n", "utf-8")
    charts(data, names)
    for tag in SETS.values():
        for f in (f"ARCH-{tag}.md", f"ABSTAIN-{tag}.md", f"raw-{tag}.json"):
            shutil.copy(RAW / f, DEST / f)
    for f in ("llm-cache.json", "title-latency.json"):
        shutil.copy(RAW / f, DEST / f)


def charts(data: dict, names: list) -> None:
    for fname, ref_only in (("mrr.png", False), ("delta.png", True)):
        fig, ax = plt.subplots(figsize=(9, 6))
        rows = names[1:] if ref_only else names
        for k, (label, d) in enumerate(data.items()):
            ys, xs, err = [], [], [[], []]
            for i, n in enumerate(rows):
                if n not in d:
                    continue
                if ref_only:
                    m, lo, hi = delta(d, n, BASE)[:3]
                else:
                    m = statistics.fmean(r["mrr"] for r in answerable(d[n]))
                ys.append(i + (k - 0.5) * 0.3)
                xs.append(m)
                if ref_only:
                    err[0].append(m - lo)
                    err[1].append(hi - m)
            color = (BLUE, ORANGE)[k]
            if ref_only:
                ax.errorbar(xs, ys, xerr=err, fmt="o", color=color, capsize=3, label=label)
            else:
                ax.barh(ys, xs, height=0.28, color=color, label=label)
        ax.set_yticks(range(len(rows)), rows)
        ax.invert_yaxis()
        if ref_only:
            ax.axvline(0, color="grey", linewidth=1)
        ax.set_title("Écart de MRR contre A1 (IC 95 %)" if ref_only else "MRR par architecture")
        ax.legend()
        fig.tight_layout()
        fig.savefig(DEST / fname, dpi=130)
        plt.close(fig)
    # abstention: retention against rejection on dev (36 answerable, 6 unanswerable)
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for label, x, y in (
        ("seuil 0,30 / A6a", 100, 0),
        ("seuil 0,425", 97, 0),
        ("A6b suffisance LLM", 44, 100),
    ):
        ax.scatter(x, y, s=60, color=BLUE)
        ax.annotate(label, (x, y), textcoords="offset points", xytext=(-4, 8), ha="right")
    ax.axvspan(90, 102, ymin=70 / 110, color=ORANGE, alpha=0.2)
    ax.set(
        xlim=(0, 102),
        ylim=(-5, 105),
        xlabel="rétention des questions avec réponse (%)",
        ylabel="rejet des questions sans réponse (%)",
        title="Abstention sur dev (zone visée en orange)",
    )
    fig.tight_layout()
    fig.savefig(DEST / "abstention.png", dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    main()
