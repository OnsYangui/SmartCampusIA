# ruff: noqa: E501  (tableaux Markdown larges)
"""Comparaison finale des trois LLM (held-out + défi code-switching) : tableaux et graphiques.

    python -m bench.final_report            (écrit bench/results/FINAL.md et final-*.png)

Vérité de référence : juge A (qwen3:8b) ; mots-clés et juge B publiés à côté ; aucune étiquette
humaine (human_review.csv vide). Intervalles : bootstrap sur les QUESTIONS (les répétitions d'une
même question ne sont pas indépendantes). Routage : choisi sur dev, évalué sur held-out.
"""

import hashlib
import json
import random
import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RES = Path(__file__).resolve().parent / "results"
MODELS = ["qwen3.5:4b", "gemma3:4b", "jais-3-3.7b"]
LANGS = ["FR", "EN", "AR", "DERJA", "ARABIZI", "MIX"]
RNG = random.Random(42)


def selected_rep(model: str, phase: str, question_id: str, reps: int = 3) -> int:
    """Same rule as bench/judge.py (amendment 2); duplicated to keep this script dependency-free."""
    digest = hashlib.sha256(f"{phase}|{question_id}|{model}".encode()).digest()
    return digest[0] % reps + 1


def load(run: str) -> list[dict]:
    path = RES / run / "raw.jsonl"
    if not path.exists():
        return []
    rows = [json.loads(x) for x in path.read_text("utf-8").splitlines()]
    multi = max((r["rep"] for r in rows), default=1) > 1
    for name, prefix in (("judge.jsonl", "a_"), ("judge-b.jsonl", "b_")):
        jp = RES / run / name
        if not jp.exists():
            continue
        verdict = {}
        for x in jp.read_text("utf-8").splitlines():
            j = json.loads(x)
            verdict[(j["model"], j["phase"], j["split"], j["id"], j["rep"])] = j
        for r in rows:
            j = verdict.get((r["model"], r["phase"], r["split"], r["id"], r["rep"]))
            if multi and r["rep"] != selected_rep(r["model"], r["phase"], r["id"]):
                continue  # extra judgments on other repetitions are kept but not used
            if j and "error" not in j:
                for k in ("correct", "invented", "abstained", "language_ok"):
                    r[prefix + k] = j.get(k)
    return rows


def by_question(rows, key):
    """(model, phase, id) -> mean of `key` over repetitions (None values ignored)."""
    acc = defaultdict(list)
    for r in rows:
        if r.get(key) is not None and "error" not in r:
            acc[(r["model"], r["phase"], r["id"])].append(float(r[key]))
    return {k: sum(v) / len(v) for k, v in acc.items()}


def boot(values, n=2000):
    if not values:
        return (float("nan"),) * 3
    m = sum(values) / len(values)
    ms = sorted(sum(RNG.choices(values, k=len(values))) / len(values) for _ in range(n))
    return m, ms[int(0.025 * n)], ms[int(0.975 * n)]


def fmt(t, pct=True):
    m, lo, hi = t
    if m != m:
        return "-"
    return f"{m:.0%} ({lo:.0%}-{hi:.0%})" if pct else f"{m:.2f} ({lo:.2f}-{hi:.2f})"


def q(values, p):
    v = sorted(x for x in values if x is not None)
    if not v:
        return None
    r = (len(v) - 1) * p / 100
    lo = int(r)
    return v[lo] + (v[min(lo + 1, len(v) - 1)] - v[lo]) * (r - lo)


def f1(x, nd=1):
    return "-" if x is None else f"{x:.{nd}f}"


def main() -> None:
    held = load("heldout-1")
    chall = load("codeswitch-1")
    dev = load("dev-1")
    out = ["# Comparaison finale des trois LLM locaux (Ollama, RTX 3050 6 Go)\n"]
    out.append(
        "Référence : juge sémantique local `qwen3:8b` (A) ; `gemma3:4b` (B) et les mots-clés "
        "servent de contrôle. **Aucune étiquette humaine** : `human_review.csv` est vide, tout "
        "résultat est donc provisoire. Intervalles : bootstrap à 95 % sur les questions.\n"
    )
    have_a = any("a_correct" in r for r in held)
    key = "a_correct" if have_a else "correct"
    out.append(
        f"Mesure principale : `{key}` ({'juge A' if have_a else 'mots-clés, juge absent'}).\n"
    )

    # ---- per-language accuracy (held-out standalone + context, then challenge)
    sets = [("held-out (standalone + context)", held), ("défi code-switching", chall)]
    langgrid = {}
    for title, rows in sets:
        if not rows:
            continue
        out.append(f"\n## Exactitude par langue : {title}\n")
        for label, k in (
            ("juge A", "a_correct"),
            ("juge B", "b_correct"),
            ("mots-clés", "correct"),
        ):
            if not any(k in r for r in rows):
                continue
            out.append(f"\n**{label}**\n")
            out += [
                "| Modèle | " + " | ".join(LANGS) + " | Tous |",
                "|" + "---|" * (len(LANGS) + 2),
            ]
            bq = by_question(rows, k)
            lang_of = {(r["model"], r["phase"], r["id"]): r["lang"] for r in rows}
            for m in MODELS:
                cells = []
                for lang in LANGS:
                    vals = [v for kk, v in bq.items() if kk[0] == m and lang_of[kk] == lang]
                    t = boot(vals)
                    if k == key and title.startswith("held"):
                        langgrid[(m, lang)] = t[0]
                    cells.append(f"{fmt(t)} n={len(vals)}" if vals else "-")
                allv = [v for kk, v in bq.items() if kk[0] == m]
                cells.append(fmt(boot(allv)))
                out.append(f"| {m} | " + " | ".join(cells) + " |")
    if chall:
        out.append("\n**Défi code-switching par type de tâche** (juge A si disponible)\n")
        out += ["| Modèle | comprehension | instruction | trap (abstention) |", "|---|---|---|---|"]
        ck = "a_correct" if any("a_correct" in r for r in chall) else "correct"
        bq = by_question(chall, ck)
        kind_of = {(r["model"], r["phase"], r["id"]): r["kind"] for r in chall}
        for m in MODELS:
            cells = []
            for kd in ("comprehension", "instruction", "trap"):
                vals = [v for kk, v in bq.items() if kk[0] == m and kind_of[kk] == kd]
                cells.append(f"{fmt(boot(vals))} n={len(vals)}" if vals else "-")
            out.append(f"| {m} | " + " | ".join(cells) + " |")

    # ---- hallucination, citations, refusal
    ctx = [r for r in held if r["phase"] == "context" and "error" not in r]
    sta = [
        r for r in held if r["phase"] == "standalone" and r["kind"] == "trap" and "error" not in r
    ]
    out.append("\n## Hallucinations, citations et refus (held-out)\n")
    out += [
        "| Modèle | Réponse fondée à tort (context, sans réponse) | Invention sur pièges (standalone, juge A) "
        "| Invention, toutes réponses (juge A) | Précision des citations | Refus à tort (context) | "
        "Refus correct (context) | Format JSON |",
        "|" + "---|" * 8,
    ]
    for m in MODELS:
        rc = [r for r in ctx if r["model"] == m]
        un = [r for r in rc if not r["answerable"]]
        an = [r for r in rc if r["answerable"]]
        halluc = f"{sum(r['hallucination'] for r in un)}/{len(un)}" if un else "-"
        tr = [r for r in sta if r["model"] == m and r.get("a_invented") is not None]
        inv = f"{sum(bool(r['a_invented']) for r in tr)}/{len(tr)}" if tr else "-"
        al = [r for r in held if r["model"] == m and r.get("a_invented") is not None]
        invall = f"{sum(bool(r['a_invented']) for r in al)}/{len(al)}" if al else "-"
        cp = [r["citation_precision"] for r in an if r.get("citation_precision") is not None]
        fr = f"{sum(r['false_refusal'] for r in an)}/{len(an)}" if an else "-"
        ref = f"{sum(not r['grounded'] for r in un)}/{len(un)}" if un else "-"
        fm = f"{sum(r['format_ok'] for r in rc)}/{len(rc)}" if rc else "-"
        out.append(
            f"| {m} | {halluc} | {inv} | {invall} | {f1(statistics.mean(cp), 2) if cp else '-'} "
            f"| {fr} | {ref} | {fm} |"
        )
    out.append(
        "\n(effectifs en réponses : 3 répétitions × questions ; 'sans réponse' = 10 questions held-out)\n"
    )

    # ---- stability
    out.append("\n## Stabilité sur 3 répétitions (held-out)\n")
    out += ["| Modèle | Texte identique | Verdict automatique identique |", "|---|---|---|"]
    for m in MODELS:
        txt, ver = defaultdict(list), defaultdict(list)
        for r in held:
            if r["model"] == m and "error" not in r:
                txt[(r["phase"], r["id"])].append(r["answer"])
                if r.get("correct") is not None:
                    ver[(r["phase"], r["id"])].append(r["correct"])
        full = [v for v in txt.values() if len(v) > 1]
        fv = [v for v in ver.values() if len(v) > 1]
        out.append(
            f"| {m} | {sum(len(set(v)) == 1 for v in full)}/{len(full)} | "
            f"{sum(len(set(v)) == 1 for v in fv)}/{len(fv)} |"
        )

    # ---- performance and hardware
    out.append("\n## Latence, débit et matériel (held-out, mêmes appels)\n")
    out += [
        "| Modèle | Phase | TTFT p50/p95 s | Total p50/p95 s | tok/s | VRAM + Mio | RAM conteneur Mio | "
        "Couches GPU | Chargement à froid s |",
        "|" + "---|" * 9,
    ]
    hw = {}
    hp = RES / "heldout-1" / "hardware.jsonl"
    if hp.exists():
        for x in hp.read_text("utf-8").splitlines():
            h = json.loads(x)
            hw[(h["model"], h["phase"])] = h
    perf = {}
    for m in MODELS:
        for ph in ("standalone", "context"):
            rs = [r for r in held if r["model"] == m and r["phase"] == ph and "error" not in r]
            if not rs:
                continue
            h = hw.get((m, ph), {})
            tps = [r["tokens_per_s"] for r in rs if r.get("tokens_per_s")]
            perf[(m, ph)] = statistics.median([r["seconds"] for r in rs])
            out.append(
                f"| {m} | {ph} | {f1(q([r['ttft'] for r in rs], 50), 2)}/{f1(q([r['ttft'] for r in rs], 95), 2)}"
                f" | {f1(q([r['seconds'] for r in rs], 50))}/{f1(q([r['seconds'] for r in rs], 95))}"
                f" | {f1(statistics.median(tps or [0]))} | {h.get('peak_vram_delta_mib', '-')} | "
                f"{h.get('peak_container_ram_mib', '-')} | {h.get('offloaded_layers', '-')} | "
                f"{f1(h.get('cold_load_s'))} |"
            )
    out.append("\nJuge `qwen3:8b` : 26/37 couches sur le GPU (hors candidats).\n")

    # ---- routing
    out.append("\n## Routage multi-modèles\n")
    devq = by_question([r for r in dev if "a_correct" in r], "a_correct")
    heldq = by_question([r for r in held if "a_correct" in r], "a_correct")
    if devq and heldq:
        dev_lang = {(r["model"], r["phase"], r["id"]): r["lang"] for r in dev}
        held_lang = {(r["model"], r["phase"], r["id"]): r["lang"] for r in held}
        choice = {}
        for lang in LANGS:
            sc = {}
            for m in MODELS:
                v = [x for k, x in devq.items() if k[0] == m and dev_lang[k] == lang]
                sc[m] = (sum(v) / len(v)) if v else -1
            choice[lang] = max(MODELS, key=lambda m: (sc[m], -perf.get((m, "context"), 9)))
        out.append(
            "Règle apprise sur dev (meilleur modèle par langue, juge A) : "
            + ", ".join(f"{k}→{v}" for k, v in choice.items())
            + "\n"
        )
        items = sorted({(k[1], k[2]) for k in heldq})
        langs = {
            (p, i): held_lang[(MODELS[0], p, i)] for p, i in items if (MODELS[0], p, i) in held_lang
        }
        items = [it for it in items if it in langs and all((m, *it) in heldq for m in MODELS)]
        single = {m: [heldq[(m, *it)] for it in items] for m in MODELS}
        routed = [heldq[(choice[langs[it]], *it)] for it in items]
        oracle = [max(heldq[(m, *it)] for m in MODELS) for it in items]
        best = max(MODELS, key=lambda m: sum(single[m]))
        diffs = [a - b for a, b in zip(routed, single[best], strict=True)]
        gain = boot(diffs)
        out += [
            "| Stratégie | Exactitude held-out (juge A) |",
            "|---|---|",
            *[f"| {m} seul | {fmt(boot(single[m]))} |" for m in MODELS],
            f"| routage par langue (règle de dev) | {fmt(boot(routed))} |",
            f"| plafond théorique (oracle par question, inutilisable en production) | {fmt(boot(oracle))} |",
            f"\nGain du routage par langue contre `{best}` seul : {fmt(gain)}  (IC 95 % bootstrap, appariés, "
            f"n={len(items)} questions).",
        ]
        out.append(
            "\n**Lecture** : le routage n'est justifié que si la borne basse du gain est > 0 et le gain ≥ 3 points, "
            "et s'il ne coûte pas un second chargement de modèle (6 Go de VRAM : un seul modèle à la fois ; "
            "chargement à froid de 4 à 14 s par changement)."
        )
        fig, ax = plt.subplots(figsize=(6.5, 3.8))
        names = [*MODELS, "routage\nlangue", "oracle"]
        vals = [boot(single[m]) for m in MODELS] + [boot(routed), boot(oracle)]
        ax.bar(
            range(len(vals)),
            [v[0] for v in vals],
            yerr=[[v[0] - v[1] for v in vals], [v[2] - v[0] for v in vals]],
            capsize=3,
        )
        ax.set_xticks(range(len(vals)), names, fontsize=8)
        ax.set_ylim(0, 1.05)
        ax.set_ylabel("exactitude (juge A)")
        ax.set_title("Un modèle seul contre le routage (held-out)")
        fig.tight_layout()
        fig.savefig(RES / "final-routing.png", dpi=130)
        plt.close(fig)
    else:
        out.append("Juge A absent : routage non évalué.")

    # ---- charts
    if langgrid:
        fig, ax = plt.subplots(figsize=(8, 3.8))
        w = 0.26
        for i, m in enumerate(MODELS):
            ax.bar(
                [j + i * w for j in range(len(LANGS))],
                [langgrid.get((m, lang), 0) or 0 for lang in LANGS],
                w,
                label=m,
            )
        ax.set_xticks([j + w for j in range(len(LANGS))], LANGS)
        ax.set_ylim(0, 1.05)
        ax.set_ylabel("exactitude (held-out)")
        ax.legend(fontsize=8)
        ax.set_title("Exactitude par langue")
        fig.tight_layout()
        fig.savefig(RES / "final-per-language.png", dpi=130)
        plt.close(fig)
    if perf:
        fig, ax = plt.subplots(figsize=(6, 3.8))
        for m in MODELS:
            if (m, "context") in perf:
                rs = [
                    r
                    for r in held
                    if r["model"] == m and r["phase"] == "context" and "error" not in r
                ]
                acc = sum(r.get(key) is True or r.get(key) == 1 for r in rs) / max(len(rs), 1)
                ax.scatter(perf[(m, "context")], acc, s=60)
                ax.annotate(m, (perf[(m, "context")], acc), fontsize=8)
        ax.set_xlabel("latence médiane context (s)")
        ax.set_ylabel("exactitude context (held-out)")
        ax.set_title("Qualité contre latence")
        fig.tight_layout()
        fig.savefig(RES / "final-quality-latency.png", dpi=130)
        plt.close(fig)
    fig, axes = plt.subplots(1, 2, figsize=(8, 3.4))
    vram = [hw.get((m, "context"), {}).get("peak_vram_delta_mib") or 0 for m in MODELS]
    ram = [hw.get((m, "context"), {}).get("peak_container_ram_mib") or 0 for m in MODELS]
    axes[0].bar(MODELS, vram)
    axes[0].set_title("VRAM au-dessus du repos (Mio)", fontsize=9)
    axes[1].bar(MODELS, ram)
    axes[1].set_title("RAM du conteneur, pic (Mio)", fontsize=9)
    for a in axes:
        a.tick_params(axis="x", labelsize=7)
    fig.tight_layout()
    fig.savefig(RES / "final-hardware.png", dpi=130)
    plt.close(fig)
    out.append(
        "\n## Graphiques\n\n`final-per-language.png`, `final-quality-latency.png`, `final-hardware.png`, `final-routing.png` dans ce dossier.\n"
    )
    (RES / "FINAL.md").write_text(chr(10).join(out), "utf-8")
    print("FINAL.md écrit")


if __name__ == "__main__":
    main()
