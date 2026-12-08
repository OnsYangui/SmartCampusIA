"""Understanding and retrieval on the Phase 2 development questions. Not an acceptance test.

    python -m scripts.rag_eval.phase2 tune|check [--show]

Routing is what `answer()` does with the real embedding model; generation is stubbed. Retrieval
is scored on questions naming a field, against the published programme pages of that field.
"""

import argparse
import asyncio
import json
import statistics
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.indexing_worker import embedder
from app.schemas.chat import ChatTurn
from app.services import answering, intent, knowledge
from scripts.rag_eval.multilingual import retrieval_scores

HERE = Path(__file__).parent


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=["tune", "check"])
    parser.add_argument("--show", action="store_true", help="print every miss")
    args = parser.parse_args()
    items = json.loads((HERE / "questions_dev_phase2.json").read_text("utf-8"))[args.split]
    settings = get_settings()
    settings.claim_verification = False
    url = make_url(settings.database_url)
    engine = create_engine(
        url.set(database=f"{url.database}_demo"),
        connect_args={"options": "-c default_transaction_read_only=on"},
    )
    embed = embedder(settings)
    with Session(engine) as session:
        pages = list(knowledge.programmes(session))

    async def stub(*a, **k) -> str:
        return json.dumps({"answer": "ok [1]", "grounded": True, "citations": [1]})

    answering.reply = stub
    right = {"language": [], "intent": [], "field": [], "institution": []}
    wrong_field, scores, misses = 0, [], []
    for row in items:
        question, language, wanted, field = row[:4]
        history = [ChatTurn(role="user", content=t) for t in (row[4] if len(row) > 4 else [])]
        schools = row[5] if len(row) > 5 else None

        first = intent.intent_of(question)
        route = intent.nearest_intent(question, embed) if first == "other" else first
        anchor = answering.previous_question(question, history)
        subject = (
            intent.subject_of(question)
            or intent.subject_of(anchor or "")
            or answering.context_subject(question, route, history)
        )
        got = {
            "language": answering.language_of(question),
            "intent": route,
            "field": subject,
        }
        expected = {"language": language, "intent": wanted, "field": field}
        if schools is not None:
            got["institution"] = answering.institution_for(question, route, history)
            expected["institution"] = schools
        for key, value in got.items():
            right[key].append(value == expected[key])
            if value != expected[key]:
                misses.append(f"{key}: {question} -> {value} (want {expected[key]})")
        wrong_field += bool(subject and subject != field)

        gold = {
            str(p.passage.document_id)
            for p in pages
            if field and knowledge.in_field(p.name, field) and (not schools or p.school in schools)
        }
        if gold:
            with Session(engine) as session:
                result = await answering.answer(session, settings, embed, question, history)
            # The excerpts in the order the model is given them.
            ranked = list(dict.fromkeys(str(p.document_id) for p in result.passages))
            scores.append(retrieval_scores(ranked, gold))
            if not scores[-1]["hit@1"]:
                misses.append(f"rank: {question} -> mrr {scores[-1]['mrr']:.2f} {result.status}")

    print(f"{args.split}: {len(items)} questions")
    for key, values in right.items():
        print(f"  {key}: {sum(values)}/{len(values)}")
    print(f"  wrong field claimed: {wrong_field}")
    means = {k: round(statistics.mean(s[k] for s in scores), 3) for k in scores[0]}
    print(f"  retrieval on {len(scores)}: {json.dumps(means)}")
    if args.show:
        print("\n".join(misses))


if __name__ == "__main__":
    asyncio.run(main())
