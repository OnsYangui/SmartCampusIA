"""Development comparison for Derja, Arabizi and mixed questions (compact, not an acceptance test).

    python -m scripts.rag_eval.multilingual baseline [norm blend rewrite ...] [--all] [--out DIR]

Runs the real `answer()` on the preview database in a read-only transaction. Variants only patch
the process. Questions: the 80 development ones (questions_dev_official.json); by default only
DERJA, ARABIZI and MIX. Nothing here is an independent test set.
"""

import argparse
import asyncio
import json
import statistics
import time
from pathlib import Path

import httpx
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.indexing_worker import embedder
from app.models.documents import Document, student_visible
from app.schemas.chat import ChatTurn
from app.services import answering, intent

HERE = Path(__file__).parent
TUNISIAN = ("DERJA", "ARABIZI", "MIX")
REWRITE = (
    "You turn a Tunisian student's question (Tunisian Arabic, Arabizi, often mixed with French) "
    "into one short French search query for a university website. Keep school names, programme "
    "names, levels and numbers. Reply with the query only."
)


def slug(url: str | None) -> str:
    return (url or "").split("://")[-1].strip("/").replace("/", "__")


def ranked(passages) -> list[str]:
    return list(dict.fromkeys(slug(p.source_url) for p in passages))


def rewritten(settings, question: str) -> str:
    response = httpx.post(
        f"{settings.ollama_base_url}/api/chat",
        json={
            "model": settings.ollama_model,
            "messages": [
                {"role": "system", "content": REWRITE},
                {"role": "user", "content": question},
            ],
            "stream": False,
            "think": False,
            "options": {"temperature": 0, "num_ctx": settings.ollama_num_ctx, "num_predict": 60},
            "keep_alive": settings.ollama_keep_alive,
        },
        timeout=120,
    )
    response.raise_for_status()
    return response.json()["message"]["content"].strip()


def tunisian(question: str) -> bool:
    return answering.language_of(question) in ("derja", "arabizi")


def patch(variant: str, settings) -> None:
    """Changes only how the query vector is built, only for Derja and Arabizi."""
    original = answering.query_vector
    if variant not in ("norm", "blend", "rewrite"):
        return
    from scripts.rag_eval.phase3 import normalize

    def query_vector(embed, question, history):
        if variant == "norm":
            return original(embed, normalize(question), history)
        if not tunisian(question):
            return original(embed, question, history)
        other = rewritten(settings, question) if variant == "rewrite" else normalize(question)
        pair = zip(original(embed, question, history), embed([other])[0], strict=True)
        return answering._normalised([a + b for a, b in pair])

    answering.query_vector = query_vector


async def run(variant: str, items: list[dict], settings, engine) -> list[dict]:
    seen: list[str] = []
    retrieve, vector = answering._retrieve, answering.query_vector

    def recording(*args, **kwargs):
        found = retrieve(*args, **kwargs)
        seen[:] = ranked(found)
        return found

    answering._retrieve = recording
    patch(variant, settings)
    rows = []
    try:
        for item in items:
            seen.clear()
            history = [
                ChatTurn(role="user", content=turn) if isinstance(turn, str) else ChatTurn(**turn)
                for turn in item.get("history") or []
            ]
            started = time.perf_counter()
            with Session(engine) as session:
                result = await answering.answer(
                    session, settings, embedder(settings), item["q"], history
                )
            cited = ranked(result.citations) if result.citations else []
            rows.append(
                {
                    "id": item["id"],
                    "lang": item["lang"],
                    "q": item["q"],
                    "gold": item["gold_docs"],
                    "status": result.status,
                    "guard": result.guard,
                    "searched": bool(seen),
                    "ranked": list(seen) or cited,
                    "cited": cited,
                    "subject": intent.subject_of(item["q"]),
                    "intent": intent.intent_of(item["q"]),
                    "seconds": round(time.perf_counter() - started, 2),
                    "answer": result.message,
                }
            )
    finally:
        answering._retrieve, answering.query_vector = retrieve, vector
    return rows


def _answered(rows: list[dict]) -> int:
    return sum(r["status"] == "answered" for r in rows)


def retrieval_scores(ranked_pages: list[str], expected: set[str]) -> dict:
    """Scores of one question against the expected pages that are published.

    hit@k: one of them is in the first k. recall@k: share of all of them found there. Neither
    can go down when k grows, because nothing in the denominator depends on k.
    """
    first = next((n for n, page in enumerate(ranked_pages, 1) if page in expected), 0)
    scores = {"mrr": 1 / first if first else 0.0}
    for k in (1, 3, 5):
        found = len(set(ranked_pages[:k]) & expected)
        scores[f"hit@{k}"] = float(found > 0)
        scores[f"recall@{k}"] = found / len(expected)
    return scores


def metrics(rows: list[dict], published: set[str]) -> dict:
    """A question whose expected pages are not published should be refused: scored apart."""
    known = [r for r in rows if set(r["gold"]) & published]
    unknown = [r for r in rows if not r["gold"]]
    absent = [r for r in rows if r["gold"] and not set(r["gold"]) & published]
    scores = [retrieval_scores(r["ranked"], set(r["gold"]) & published) for r in known]
    seconds = sorted(r["seconds"] for r in rows)
    return {
        "answerable": len(known),
        **{name: round(statistics.mean(s[name] for s in scores), 3) for name in scores[0]},
        "gold_cited": sum(bool(set(r["cited"]) & set(r["gold"])) for r in known),
        "false_refusals": sum(r["status"] != "answered" for r in known),
        "unanswerable_answered": f"{_answered(unknown)}/{len(unknown)}",
        "absent_answered": f"{_answered(absent)}/{len(absent)}",
        "median_s": round(statistics.median(seconds), 2),
        "p95_s": seconds[int(0.95 * (len(seconds) - 1))],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("variants", nargs="+")
    parser.add_argument("--all", action="store_true", help="the 80 questions, every language")
    parser.add_argument("--out", type=Path, default=Path("bench/results/multilingual"))
    args = parser.parse_args()
    data = json.loads((HERE / "questions_dev_official.json").read_text("utf-8"))
    items = data if isinstance(data, list) else data.get("questions") or data["items"]
    items = [i for i in items if args.all or i["lang"] in TUNISIAN]
    settings = get_settings()
    url = make_url(settings.database_url)
    engine = create_engine(
        url.set(database=f"{url.database}_demo"),
        connect_args={"options": "-c default_transaction_read_only=on"},
    )
    args.out.mkdir(parents=True, exist_ok=True)
    with Session(engine) as session:
        published = {
            slug(url)
            for url in session.scalars(
                select(Document.source_uri).where(
                    Document.source_type == "web_page", *student_visible()
                )
            )
        }
    for variant in args.variants:
        rows = asyncio.run(run(variant, items, settings, engine))
        name = f"{variant}{'-all' if args.all else ''}.json"
        (args.out / name).write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
        print(variant, json.dumps(metrics(rows, published)))


if __name__ == "__main__":
    main()
