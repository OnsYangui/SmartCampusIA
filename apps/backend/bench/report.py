"""Tables (Markdown) et graphiques à partir de raw.jsonl et hardware.jsonl d'une exécution.

python -m bench.report bench/results/<run>      (sans dépendance à l'application)
"""

import hashlib
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

LANGS = ["FR", "EN", "AR", "DERJA", "ARABIZI", "MIX"]


def selected_rep(model: str, phase: str, question_id: str, reps: int = 3) -> int:
    """Same rule as bench/judge.py (amendment 2); duplicated to keep this script dependency-free."""
    digest = hashlib.sha256(f"{phase}|{question_id}|{model}".encode()).digest()
    return digest[0] % reps + 1


def wilson(k: int, n: int) -> tuple[float, float]:
    if not n:
        return (0.0, 0.0)
    z, p = 1.96, k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - m) / d, (c + m) / d)


def pct(rows, key, want=True):
    known = [r[key] for r in rows if r.get(key) is not None]
    if not known:
        return "-"
    k = sum(1 for v in known if v is want)
    lo, hi = wilson(k, len(known))
    return f"{k / len(known):.0%} ({lo:.0%}-{hi:.0%}, n={len(known)})"


def q(values, p):
    v = sorted(x for x in values if x is not None)
    if not v:
        return None
    r = (len(v) - 1) * p / 100
    lo = int(r)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (r - lo)


def f(x, nd=1):
    return "-" if x is None else f"{x:.{nd}f}"


def main(run: Path) -> None:
    rows = [json.loads(line) for line in (run / "raw.jsonl").read_text("utf-8").splitlines()]
    multi = max((r["rep"] for r in rows), default=1) > 1
    for name, prefix in (("judge.jsonl", "j_"), ("judge-b.jsonl", "jb_")):
        if (run / name).exists():
            verdict = {}
            for line in (run / name).read_text("utf-8").splitlines():
                j = json.loads(line)
                verdict[(j["model"], j["phase"], j["split"], j["id"], j["rep"])] = j
            for r in rows:
                j = verdict.get((r["model"], r["phase"], r["split"], r["id"], r["rep"]))
                if multi and r["rep"] != selected_rep(r["model"], r["phase"], r["id"]):
                    continue  # judgments on non-selected repetitions are not used
                if j and "error" not in j:
                    r[prefix + "correct"] = j.get("correct")
                    r[prefix + "invented"] = j.get("invented")
                    r[prefix + "language_ok"] = j.get("language_ok")
    hw = {}
    if (run / "hardware.jsonl").exists():
        for line in (run / "hardware.jsonl").read_text("utf-8").splitlines():
            h = json.loads(line)
            hw[(h["model"], h["phase"], h["split"])] = h
    out = [f"# Résultats : {run.name}\n"]
    for phase, split in sorted({(r["phase"], r["split"]) for r in rows}):
        sub = [r for r in rows if r["phase"] == phase and r["split"] == split]
        models = list(dict.fromkeys(r["model"] for r in sub))
        out.append(f"\n## {phase} / {split}\n")
        out.append(
            "Intervalle de Wilson à 95 %. `correct` = bonne réponse selon les contrôles "
            "automatiques ; la relecture humaine reste nécessaire (voir human_review).\n"
        )
        head = (
            "| Modèle | Correct mots-clés | Correct juge A | Correct juge B | Invention juge A | "
            "Hallucination (règles) | Langue (écriture) | Refus à tort | Format |"
        )
        out += [head, "|" + "---|" * 9]
        for m in models:
            ok = [x for x in sub if x["model"] == m and "error" not in x]
            halluc_pool = [x for x in ok if x.get("hallucination") is not None]
            out.append(
                f"| {m} | {pct(ok, 'correct')} | {pct(ok, 'j_correct')} | "
                f"{pct(ok, 'jb_correct')} | "
                f"{pct(ok, 'j_invented')} | {pct(halluc_pool, 'hallucination')} | "
                f"{pct(ok, 'language_ok')} | {pct(ok, 'false_refusal')} | {pct(ok, 'format_ok')} |"
            )
        out.append("\n**Performance et matériel** (mêmes appels)\n")
        out += [
            "| Modèle | TTFT p50/p95 s | Total p50/p95 s | tok/s | VRAM + Mio | RAM cont. Mio | "
            "Couches GPU | Chargement à froid s | Erreurs |",
            "|" + "---|" * 9,
        ]
        for m in models:
            r = [x for x in sub if x["model"] == m]
            ok = [x for x in r if "error" not in x]
            h = hw.get((m, phase, split), {})
            tps = [x["tokens_per_s"] for x in ok if x.get("tokens_per_s")]
            out.append(
                f"| {m} | {f(q([x['ttft'] for x in ok], 50), 2)}/"
                f"{f(q([x['ttft'] for x in ok], 95), 2)} | {f(q([x['seconds'] for x in ok], 50))}/"
                f"{f(q([x['seconds'] for x in ok], 95))} | {f(statistics.median(tps or [0]))} | "
                f"{h.get('peak_vram_delta_mib', '-')} | {h.get('peak_container_ram_mib', '-')} | "
                f"{h.get('offloaded_layers', '-')} | {f(h.get('cold_load_s'))} | "
                f"{len(r) - len(ok)}/{len(r)} |"
            )
        grid = {}
        for label, key in (
            ("mots-clés", "correct"),
            ("juge A (qwen3:8b)", "j_correct"),
            ("juge B (gemma3:4b)", "jb_correct"),
        ):
            out.append(f"\n**Correct par langue, {label}**\n")
            out += ["| Modèle | " + " | ".join(LANGS) + " |", "|" + "---|" * (len(LANGS) + 1)]
            for m in models:
                cells = []
                for lang in LANGS:
                    rr = [
                        x
                        for x in sub
                        if x["model"] == m
                        and x["lang"] == lang
                        and "error" not in x
                        and x.get(key) is not None
                    ]
                    k = sum(1 for x in rr if x.get(key))
                    if key == "j_correct":
                        grid[(m, lang)] = k / len(rr) if rr else float("nan")
                    cells.append(f"{k}/{len(rr)}" if rr else "-")
                out.append(f"| {m} | " + " | ".join(cells) + " |")
        # reproducibility: identical answers across repetitions
        reps = defaultdict(list)
        for x in sub:
            reps[(x["model"], x["id"])].append(x["answer"])
        stab = {
            m: [len(set(v)) == 1 for (mm, _), v in reps.items() if mm == m and len(v) > 1]
            for m in models
        }
        if any(stab.values()):
            out.append(
                "\n**Stabilité** (réponse identique sur toutes les répétitions) : "
                + ", ".join(f"{m} {sum(v)}/{len(v)}" for m, v in stab.items() if v)
            )
        # charts
        fig, ax = plt.subplots(figsize=(1.4 + 0.9 * len(LANGS), 0.6 + 0.45 * len(models)))
        data = [[grid[(m, lang)] for lang in LANGS] for m in models]
        im = ax.imshow(data, vmin=0, vmax=1, cmap="viridis", aspect="auto")
        ax.set_xticks(range(len(LANGS)), LANGS)
        ax.set_yticks(range(len(models)), models)
        for i, rowv in enumerate(data):
            for j, v in enumerate(rowv):
                ax.text(
                    j,
                    i,
                    "-" if v != v else f"{v:.0%}",
                    ha="center",
                    va="center",
                    color="white" if v != v or v < 0.6 else "black",
                    fontsize=8,
                )
        fig.colorbar(im, ax=ax, label="part correcte")
        ax.set_title(f"{phase} / {split} : correct par langue")
        fig.tight_layout()
        fig.savefig(run / f"heatmap-{phase}-{split}.png", dpi=130)
        plt.close(fig)
        fig, ax = plt.subplots(figsize=(6, 4))
        for m in models:
            ok = [x for x in sub if x["model"] == m and "error" not in x]
            if ok:
                ax.scatter(
                    statistics.median([x["seconds"] for x in ok]),
                    sum(1 for x in ok if x.get("correct")) / len(ok),
                    s=50,
                )
                ax.annotate(
                    m,
                    (
                        statistics.median([x["seconds"] for x in ok]),
                        sum(1 for x in ok if x.get("correct")) / len(ok),
                    ),
                    fontsize=7,
                )
        ax.set_xlabel("latence totale médiane (s)")
        ax.set_ylabel("part correcte")
        ax.set_title(f"{phase} / {split} : qualité contre latence")
        fig.tight_layout()
        fig.savefig(run / f"quality-latency-{phase}-{split}.png", dpi=130)
        plt.close(fig)
    review = sorted({(r["phase"], r["id"]) for r in rows if r.get("human_review")})
    out.append(
        f"\n## À valider par un humain\n\n{len(review)} questions (dialectes, code-switching, "
        "abstention) : voir `human_review` dans raw.jsonl.\n"
    )
    (run / "report.md").write_text("\n".join(out), "utf-8")
    print(f"report.md et graphiques écrits dans {run}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
