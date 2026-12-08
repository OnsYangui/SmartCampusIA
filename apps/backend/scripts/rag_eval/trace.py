"""Every stage of each answer of a conversation file, over the preview database.

python -m scripts.rag_eval.trace <conversations.json> <out.jsonl> [--recorded-history]

--recorded-history replays each turn after the answers the person actually received ("before").
"""

import asyncio
import json
import sys
import time
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.indexing_worker import embedder
from app.schemas.chat import ChatTurn
from app.services import answering, chat
from app.services.memory import RECENT_QUESTIONS, summarize

STAGES: dict = {}


def _spy(name: str, record):
    real = getattr(answering, name)

    def wrapper(*args, **kwargs):
        out = real(*args, **kwargs)
        record(args, out)
        return out

    setattr(answering, name, wrapper)


def _passages(found) -> list[dict]:
    return [
        {
            "title": p.document_title[:60],
            "url": (p.source_url or "")[8:],
            "sim": None if p.similarity is None else round(p.similarity, 3),
            "score": round(p.score, 4),
            "text": p.content[:300],
        }
        for p in found
    ]


async def main(source: str, target: str, recorded: bool) -> None:
    settings = get_settings()
    url = make_url(settings.database_url)
    engine = create_engine(url.set(database=f"{url.database}_demo"))
    embed = embedder(settings)
    real_reply = chat.reply

    async def reply(settings_, question, history, summary, context):
        STAGES["prompt"] = chat.build_request(settings_, question, history, summary, context)[
            "messages"
        ]
        STAGES["raw"] = await real_reply(settings_, question, history, summary, context)
        return STAGES["raw"]

    answering.reply = reply
    _spy("_retrieve", lambda a, out: STAGES.update(retrieved=_passages(out)))
    _spy("select_evidence", lambda a, out: STAGES.update(evidence=_passages(out)))
    _spy("previous_question", lambda a, out: STAGES.update(anchor=out))
    data = json.loads(Path(source).read_text(encoding="utf-8"))
    with Session(engine) as session, open(target, "w", encoding="utf-8") as out:
        for number, turns in enumerate(data["conversations"]):
            history: list[ChatTurn] = []
            for index, turn in enumerate(turns):
                STAGES.clear()
                asked = [t.content for t in history if t.role == "user"]
                window = history[-settings.memory_window_messages :]
                summary = summarize(asked[:-RECENT_QUESTIONS])
                started = time.perf_counter()
                result = await answering.answer(
                    session, settings, embed, turn["q"], window, summary
                )
                row = {
                    "c": number,
                    "i": index,
                    "q": turn["q"],
                    "language": answering.language_of(turn["q"]),
                    "summary": summary,
                    **STAGES,
                    "status": result.status,
                    "guard": result.guard,
                    "answer": result.message,
                    "cited": [
                        [c.number, c.source_url or c.document_title] for c in result.citations
                    ],
                    "seconds": round(time.perf_counter() - started, 1),
                }
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
                out.flush()
                said = turn.get("before", result.message) if recorded else result.message
                history += [
                    ChatTurn(role="user", content=turn["q"]),
                    ChatTurn(role="assistant", content=said[:2000]),
                ]
    print("fini")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2], "--recorded-history" in sys.argv))
