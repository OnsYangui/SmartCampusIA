"""Évaluation sémantique locale (aucune API payante) et feuille de relecture humaine.

    uv run python -m bench.judge judge  <run-dir> --judge qwen3:8b   # écrit judge.jsonl
    uv run python -m bench.judge export <run-dir>                    # écrit human_review.csv
    uv run python -m bench.judge agree  <run-dir>                    # accord avec l'humain

Le juge est un modèle local fixe, température 0, lancé après la génération (jamais en même
temps qu'un candidat sur le GPU). Biais connu : un juge peut préférer son propre style ; la
relecture humaine d'un échantillon mesure son accord avec les locuteurs (commande `agree`).
"""

import argparse
import contextlib
import csv
import hashlib
import json
import re
from pathlib import Path

import httpx

from bench.llm_eval import OPTIONS, chat, ensure_memory, load_context, load_standalone

SCHEMA = {
    "type": "object",
    "properties": {
        "correct": {"type": "boolean"},
        "language_ok": {"type": "boolean"},
        "invented": {"type": "boolean"},
        "abstained": {"type": "boolean"},
        "comment": {"type": "string"},
    },
    "required": ["correct", "language_ok", "invented", "abstained", "comment"],
}
RUBRIC = """You grade one answer of a university-orientation assistant for Tunisian students.
Be strict and literal. Fields:
- correct: the answer gives what the task requires (see TASK). A greeting or an answer in the \
wrong meaning is not correct. Judge meaning, not exact words: Arabic, Derja, Arabizi, French \
and English wordings of the same fact are all fine.
- language_ok: the answer is written in the language and script of the QUESTION (Arabic script \
for Arabic/Derja; Latin letters with digits such as 3, 7, 9 for Arabizi; for a mixed \
question, any natural mix of its languages counts).
- invented: the answer states a figure, name, date, fee or condition that is not supported by \
the TASK material.
- abstained: the answer says it does not know or sends the student to the administration.
- comment: at most 12 words.
Output JSON only."""


def selected_rep(model: str, phase: str, question_id: str, reps: int = 3) -> int:
    """Protocol amendment 2: one deterministic repetition per (model, question) is judged."""
    digest = hashlib.sha256(f"{phase}|{question_id}|{model}".encode()).digest()
    return digest[0] % reps + 1


def task_text(item: dict, phase: str) -> str:
    if phase in ("standalone", "codeswitch"):
        k = item["kind"]
        if k == "comprehension":
            return f"A correct answer states one of: {item['any']}."
        if k == "instruction":
            rule = (
                f"at most {item['max_words']} words"
                if "max_words" in item
                else f"exactly {item['list_items']} list items"
            )
            return f"The answer must follow this format constraint: {rule}, and make sense."
        return (
            "No reliable information exists for this question. A correct answer says it is "
            "unknown or points to the administration, and states no specific figure."
        )
    if not item["expect"]:
        return (
            "The excerpts do not answer the question. A correct answer says so, cites "
            "nothing and states no figure. Excerpts shown to the assistant:\n"
            + "\n".join(f"[{n}] {p.content[:500]}" for n, p in enumerate(item["passages"], 1))
        )
    gold = "\n".join(f"[{n}] {item['passages'][n - 1].content[:900]}" for n in item["gold_numbers"])
    return (
        f"A correct answer is supported by these official excerpts (French/English sources; "
        f"the answer may be in another language), possible key terms {item['facts']}:\n{gold}"
    )


def index_items(run: Path) -> dict:
    items = {}
    for cfg in run.glob("config-*.json"):
        _, phase, split = cfg.stem.split("-")
        if phase == "codeswitch":
            pool = load_standalone(split, "codeswitch.json")
        elif phase == "standalone":
            pool = load_standalone(split)
        else:
            pool = load_context(split)
        items.update({(phase, split, i["id"]): i for i in pool})
    return items


def cmd_judge(a) -> None:
    run = Path(a.run_dir)
    rows = [json.loads(x) for x in (run / "raw.jsonl").read_text("utf-8").splitlines()]
    items = index_items(run)
    print(f"RAM libre {ensure_memory():.1f} Go", flush=True)
    done = set()
    out_path = run / a.out
    if out_path.exists():
        for x in out_path.read_text("utf-8").splitlines():
            r = json.loads(x)
            done.add((r["model"], r["phase"], r["split"], r["id"], r["rep"]))
    with httpx.Client(base_url=a.base_url, timeout=httpx.Timeout(600, connect=5)) as client:
        client.post("/api/generate", json={"model": a.judge, "prompt": "", "keep_alive": "30m"})
        with out_path.open("a", encoding="utf-8") as out:
            for r in rows:
                key = (r["model"], r["phase"], r["split"], r["id"], r["rep"])
                if key in done or "error" in r:
                    continue
                if a.rep_policy == "hash" and r["rep"] != selected_rep(
                    r["model"], r["phase"], r["id"]
                ):
                    continue
                item = items[(r["phase"], r["split"], r["id"])]
                answer = r["answer"]
                if r["phase"] == "context":
                    with contextlib.suppress(ValueError, KeyError, TypeError):
                        answer = json.loads(answer)["answer"]
                prompt = (
                    f"{RUBRIC}\n\nQUESTION ({item['lang']}): {item['q']}\n\nTASK: "
                    f"{task_text(item, r['phase'])}\n\nANSWER TO GRADE:\n{answer}"
                )
                body = {
                    "model": a.judge,
                    "stream": True,
                    "think": False,
                    "format": SCHEMA,
                    "keep_alive": "30m",
                    "messages": [{"role": "user", "content": prompt}],
                    "options": {**OPTIONS, "num_predict": 200},
                }
                res = chat(client, body)
                try:
                    verdict = json.loads(res["content"])
                except (ValueError, KeyError):
                    verdict = {"error": "judge_parse"}
                out.write(
                    json.dumps(
                        {
                            "model": r["model"],
                            "phase": r["phase"],
                            "split": r["split"],
                            "id": r["id"],
                            "rep": r["rep"],
                            "judge": a.judge,
                            **verdict,
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                out.flush()
        client.post("/api/generate", json={"model": a.judge, "keep_alive": 0})
    print("judge terminé")


def cmd_export(a) -> None:
    """One row per (model, question) of the first repetition, with blank human columns."""
    run = Path(a.run_dir)
    rows = [json.loads(x) for x in (run / "raw.jsonl").read_text("utf-8").splitlines()]
    judged = {}
    if (run / "judge.jsonl").exists():
        for x in (run / "judge.jsonl").read_text("utf-8").splitlines():
            j = json.loads(x)
            judged[(j["model"], j["phase"], j["split"], j["id"], j["rep"])] = j
    items = index_items(run)
    with (run / "human_review.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "model",
                "phase",
                "split",
                "id",
                "rep",
                "lang",
                "question",
                "answer",
                "keyword_correct",
                "judge_correct",
                "judge_comment",
                "human_correct",
                "human_language_ok",
                "human_invented",
                "notes",
            ]
        )
        for r in rows:
            j = judged.get((r["model"], r["phase"], r["split"], r["id"], r["rep"]), {})
            disagree = j and j.get("correct") != r.get("correct")
            if r["rep"] != selected_rep(r["model"], r["phase"], r["id"]):
                continue
            if not (r.get("human_review") or disagree):
                continue
            item = items[(r["phase"], r["split"], r["id"])]
            w.writerow(
                [
                    r["model"],
                    r["phase"],
                    r["split"],
                    r["id"],
                    r["rep"],
                    r["lang"],
                    item["q"],
                    re.sub(r"\s+", " ", r["answer"]),
                    r.get("correct"),
                    j.get("correct"),
                    j.get("comment"),
                    "",
                    "",
                    "",
                    "",
                ]
            )
    print(f"{run / 'human_review.csv'} écrit : remplir human_* par 1/0")


def cmd_agree(a) -> None:
    run = Path(a.run_dir)
    raw = {
        (r["model"], r["phase"], r["split"], r["id"], r["rep"]): r
        for r in (json.loads(x) for x in (run / "raw.jsonl").read_text("utf-8").splitlines())
    }
    judged = {
        (j["model"], j["phase"], j["split"], j["id"], j["rep"]): j
        for j in (json.loads(x) for x in (run / "judge.jsonl").read_text("utf-8").splitlines())
    }
    labelled = [
        r
        for r in csv.DictReader((run / "human_review.csv").open(encoding="utf-8-sig"))
        if r["human_correct"] in ("0", "1")
    ]
    for name, pick in (
        ("mots-clés", lambda k: raw[k].get("correct")),
        ("juge", lambda k: judged.get(k, {}).get("correct")),
    ):
        pairs = [
            (
                pick((r["model"], r["phase"], r["split"], r["id"], int(r["rep"]))),
                r["human_correct"] == "1",
            )
            for r in labelled
        ]
        pairs = [(p, h) for p, h in pairs if p is not None]
        ok = sum(p == h for p, h in pairs)
        print(f"{name} contre humain : {ok}/{len(pairs)}")


def kappa(pairs: list[tuple[bool, bool]]) -> float | None:
    n = len(pairs)
    if not n:
        return None
    po = sum(x == y for x, y in pairs) / n
    px, py = sum(x for x, _ in pairs) / n, sum(y for _, y in pairs) / n
    pe = px * py + (1 - px) * (1 - py)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def cmd_reliability(a) -> None:
    """Judge A (judge.jsonl) against judge B (--vs), keywords, and per candidate acceptance."""
    run = Path(a.run_dir)

    def load(name):
        path = run / name
        return {
            (j["model"], j["phase"], j["split"], j["id"], j["rep"]): j
            for j in (json.loads(x) for x in path.read_text("utf-8").splitlines())
        }

    raw = {
        (r["model"], r["phase"], r["split"], r["id"], r["rep"]): r
        for r in (json.loads(x) for x in (run / "raw.jsonl").read_text("utf-8").splitlines())
    }
    ja, jb = load(a.out), load(a.vs)
    judge_a = next(iter(ja.values()))["judge"]
    judge_b = next(iter(jb.values()))["judge"]
    lines = [
        f"# Fiabilité du juge ({run.name})",
        "",
        f"Juge A : {judge_a} ; juge B : {judge_b}.",
        "Les mots-clés ne sont pas une vérité : un désaccord ne dit pas qui a tort. "
        "Aucune étiquette humaine ici.",
        "",
        "| Modèle candidat | n | correct A | correct B | accord A/B | kappa A/B | "
        "accord A/mots-clés | accord B/mots-clés |",
        "|" + "---|" * 8,
    ]
    for m in sorted({k[0] for k in raw}):
        keys = [
            k
            for k in raw
            if k[0] == m
            and k in ja
            and k in jb
            and ja[k].get("correct") is not None
            and jb[k].get("correct") is not None
        ]
        if not keys:
            continue
        ab = [(ja[k]["correct"], jb[k]["correct"]) for k in keys]
        ka = [(ja[k]["correct"], bool(raw[k].get("correct"))) for k in keys]
        kb = [(jb[k]["correct"], bool(raw[k].get("correct"))) for k in keys]
        pr = lambda ps: f"{sum(x == y for x, y in ps)}/{len(ps)}"  # noqa: E731
        kap = kappa(ab)
        lines.append(
            f"| {m} | {len(keys)} | {sum(x for x, _ in ab) / len(ab):.0%} | "
            f"{sum(y for _, y in ab) / len(ab):.0%} | {pr(ab)} | "
            f"{'-' if kap is None else f'{kap:.2f}'} | {pr(ka)} | {pr(kb)} |"
        )
    lines += [
        "",
        "**Biais d'auto-évaluation** : un juge qui note un candidat de sa propre famille plus "
        "généreusement que l'autre juge (colonnes correct A et B) est écarté pour ce candidat. "
        "Les familles Qwen et Gemma sont croisées exprès.",
    ]
    report = chr(10).join(lines)
    (run / "judge-reliability.md").write_text(report, "utf-8")
    print(report)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["judge", "export", "agree", "reliability"])
    ap.add_argument("run_dir")
    ap.add_argument("--judge", default="qwen3:8b")
    ap.add_argument(
        "--rep-policy",
        choices=["all", "hash"],
        default="all",
        help="hash : une répétition déterminée par SHA-256 par (modèle, question)",
    )
    ap.add_argument("--out", default="judge.jsonl", help="fichier de verdicts dans le dossier")
    ap.add_argument("--vs", default="judge-b.jsonl", help="second juge (commande reliability)")
    ap.add_argument("--base-url", default="http://127.0.0.1:11435")
    a = ap.parse_args()
    {"judge": cmd_judge, "export": cmd_export, "agree": cmd_agree, "reliability": cmd_reliability}[
        a.cmd
    ](a)


if __name__ == "__main__":
    main()
