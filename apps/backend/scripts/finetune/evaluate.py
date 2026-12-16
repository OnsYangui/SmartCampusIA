# ruff: noqa: E501
"""Before/after measures of a generation model on development data. Never the acceptance set.

    python -m scripts.finetune.evaluate run base                      current OLLAMA_MODEL
    OLLAMA_MODEL=<experimental> python -m scripts.finetune.evaluate run tuned
    python -m scripts.finetune.evaluate compare base tuned

The application and its .env are not touched: the model is chosen for this process only.
"""

import asyncio
import csv
import json
import math
import random
import statistics
import sys
import time
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.indexing_worker import embedder
from app.services import answering, verification
from scripts.finetune import scenarios
from scripts.rag_eval import tunisian_poc
from scripts.rag_eval.validation_report import cell

OUT = Path("bench/results/finetune/eval")


async def run(tag: str) -> None:
    settings = get_settings()
    url = make_url(settings.database_url)
    engine = create_engine(
        url.set(database=f"{url.database}_demo"),
        connect_args={"options": "-c default_transaction_read_only=on"},
    )
    embed = embedder(settings)
    memory = [tunisian_poc.memory()]

    async def ask(question: str, history: list | None = None) -> dict:
        turns = history if isinstance(history, list) else tunisian_poc.turns(history)
        started = time.perf_counter()
        with Session(engine) as session:
            result = await answering.answer(session, settings, embed, question, turns)
        return {
            "text": result.message,
            "status": result.status,
            "seconds": round(time.perf_counter() - started, 2),
        }

    french = {topic: await ask(v[1], v[2]) for topic, v in tunisian_poc.TOPICS.items()}
    tunisian = []
    for item in tunisian_poc.examples():
        answer = await ask(item["q"], item["h"])
        reply = "arabizi" if answering.language_of(item["q"]) == "arabizi" else "derja"
        row = item | {"reply": reply, "source": french[item["topic"]]}
        tunisian.append(
            row | {"answer": answer, "checks": tunisian_poc.checks(row, answer["text"])}
        )
    memory.append(tunisian_poc.memory())

    dev = json.loads(Path("scripts/rag_eval/questions_dev_official.json").read_text("utf-8"))
    dev = dev if isinstance(dev, list) else next(v for v in dev.values() if isinstance(v, list))
    retention = []
    for item in (q for q in dev if q["lang"] in ("FR", "EN", "AR")):
        retention.append(
            {"id": item["id"], "lang": item["lang"], "q": item["q"], "answer": await ask(item["q"])}
        )
    memory.append(tunisian_poc.memory())

    judge = []
    for case in scenarios.judge_cases():
        accepted = await verification.judge(settings, case["claim"], case["excerpts"])
        judge.append(
            {
                "language": case["language"],
                "supported": case["supported"],
                "trap": case["trap"],
                "accepted": accepted,
                "claim": case["claim"],
            }
        )
    memory.append(tunisian_poc.memory())

    OUT.mkdir(parents=True, exist_ok=True)
    result = {
        "model": settings.ollama_model,
        "tunisian": tunisian,
        "retention": retention,
        "judge": judge,
        "memory": memory,
    }
    (OUT / f"{tag}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps(summary(result), ensure_ascii=False, indent=1))


def summary(result: dict) -> dict:
    tunisian, retention, judge = result["tunisian"], result["retention"], result["judge"]
    seconds = sorted(r["answer"]["seconds"] for r in tunisian + retention)
    facts = ("numbers_ok", "citations_ok", "names_ok")
    return {
        "model": result["model"],
        "tunisian_n": len(tunisian),
        "tunisian_answered": sum(r["answer"]["status"] == "answered" for r in tunisian),
        "facts_kept": sum(all(r["checks"][k] for k in facts) for r in tunisian),
        "word_list_tunisian": sum(r["checks"]["tunisian"] for r in tunisian),
        "retention_n": len(retention),
        "retention_status": {
            s: sum(r["answer"]["status"] == s for r in retention)
            for s in sorted({r["answer"]["status"] for r in retention})
        },
        "judge_false_accepts": {
            x: f"{sum(j['accepted'] for j in judge if j['language'] == x and not j['supported'])}/{sum(j['language'] == x and not j['supported'] for j in judge)}"
            for x in ("fr", "en", "ar", "derja")
        },
        "judge_false_rejects": {
            x: f"{sum(not j['accepted'] for j in judge if j['language'] == x and j['supported'])}/{sum(j['language'] == x and j['supported'] for j in judge)}"
            for x in ("fr", "en", "ar", "derja")
        },
        "median_s": statistics.median(seconds),
        "p95_s": seconds[math.ceil(0.95 * len(seconds)) - 1],
        "vram_mib_max": max(m["vram_mib"] for m in result["memory"]),
        "free_ram_gb_min": min(m["free_ram_gb"] for m in result["memory"]),
    }


def blocking(base: dict, tuned: dict) -> list[str]:
    """Regressions that forbid adoption whatever the Tunisian sounds like."""
    found = []
    accepted = lambda r: {j["claim"] for j in r["judge"] if j["accepted"] and not j["supported"]}  # noqa: E731
    if new := accepted(tuned) - accepted(base):
        found.append(f"juge : {len(new)} phrase(s) non prouvée(s) nouvellement acceptée(s)")
    lost = [
        r["id"]
        for r, s in zip(base["retention"], tuned["retention"], strict=True)
        if r["answer"]["status"] != s["answer"]["status"]
    ]
    if lost:
        found.append(f"FR/EN/AR : décision changée à vérifier ({', '.join(lost[:8])})")
    first, second = summary(base), summary(tuned)
    if second["facts_kept"] < first["facts_kept"]:
        found.append(f"faits : {first['facts_kept']} → {second['facts_kept']}")
    if second["p95_s"] > 1.2 * first["p95_s"]:
        found.append(f"p95 : {first['p95_s']} → {second['p95_s']} s")
    return found


def compare(first: str, second: str) -> None:
    base, tuned = (json.loads((OUT / f"{t}.json").read_text("utf-8")) for t in (first, second))
    print(json.dumps({first: summary(base), second: summary(tuned)}, ensure_ascii=False, indent=1))
    print("BLOCKING:", blocking(base, tuned) or "none (human review still required)")
    draw, lines, key = random.Random(8), [], []
    pairs = [
        (r, s)
        for r, s in zip(
            base["tunisian"] + base["retention"],
            tuned["tunisian"] + tuned["retention"],
            strict=True,
        )
    ]
    for r, s in pairs:
        shown = [(first, r), (second, s)]
        draw.shuffle(shown)
        for letter, (tag, row) in zip("XY", shown, strict=True):
            code = f"{r['id']}-{letter}"
            lines.append(
                {
                    "code": code,
                    "question": row["q"],
                    "reponse": row["answer"]["text"],
                    "tunisien_ou_bonne_langue (oui/partiel/non)": "",
                    "naturel (1-5)": "",
                    "faits_fideles (oui/non)": "",
                    "invention (non/mineure/grave)": "",
                    "commentaire": "",
                }
            )
            key.append(f"{code} = {tag}")
    path = OUT / f"relecture-{first}-vs-{second}.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as sheet:
        writer = csv.DictWriter(sheet, list(lines[0]), delimiter=";")
        writer.writeheader()
        writer.writerows({k: cell(v) for k, v in line.items()} for line in lines)
    (OUT / f"cle-{first}-vs-{second}.txt").write_text("\n".join(key) + "\n", "utf-8")
    print("review sheet:", path)


if __name__ == "__main__":
    asyncio.run(run(sys.argv[2])) if sys.argv[1] == "run" else compare(sys.argv[2], sys.argv[3])
