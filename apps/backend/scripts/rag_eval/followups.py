"""60 follow-up cases: detection, and whether the subject's page is still retrieved.

python -m scripts.rag_eval.followups      (Ollama up, corpus loaded in the *_test database)

48 cases are CONSTRUCTED (a generic follow-up after each single dev question, same language) and
12 are the follow-ups of the official dev set. None comes from a real visitor.
"""

import json
from collections import Counter
from itertools import cycle
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.indexing_worker import embedder
from app.schemas.chat import ChatTurn
from app.services.answering import SEARCH_LIMIT, previous_question, query_vector
from app.services.retrieval import search
from scripts.e2e_server import _test_url

HERE = Path(__file__).parent
TEMPLATES = {
    "FR": ["Et la durée ?", "Quels sont les débouchés de cette formation ?"],
    "EN": ["And how long does it take?", "What are the career options after that program?"],
    "AR": ["وما هي مدتها؟", "وما هي آفاقها المهنية؟"],
    "DERJA": ["وقداش تدوم القراية فيها؟", "وشنوة نخدم بعدها؟"],
    "ARABIZI": ["w 9addech tdoum el 9raya fiha ?", "w chnouwa nekhdem ba3dha ?"],
    "MIX": ["Et la durée mta3ha ?", "w les débouchés fiha ?"],
}


def cases() -> list[dict]:
    data = json.loads((HERE / "questions_dev_official.json").read_text("utf-8"))
    questions = data["questions"] if isinstance(data, dict) else data
    turns = {lang: cycle(values) for lang, values in TEMPLATES.items()}
    built = [
        {
            "lang": q["lang"],
            "history": [q["q"]],
            "q": next(turns[q["lang"]]),
            "gold": q["gold_docs"],
        }
        for q in questions
        if q["gold_docs"] and not q.get("history")
    ]
    existing = [
        {"lang": q["lang"], "history": q["history"], "q": q["q"], "gold": q["gold_docs"]}
        for q in questions
        if q["gold_docs"] and q.get("history")
    ]
    return built + existing


def main() -> None:
    settings = get_settings()
    embed = embedder(settings)
    detected, alone, anchored = Counter(), Counter(), Counter()
    total = Counter()
    missed = []
    with Session(create_engine(_test_url(settings.database_url))) as session:
        names = {
            key: Path(uri).stem
            for key, uri in session.execute(text("SELECT id, source_uri FROM documents"))
        }
        for case in cases():
            history = [
                ChatTurn(role="user", content=t) if isinstance(t, str) else ChatTurn(**t)
                for t in case["history"]
            ]
            lang = case["lang"]
            total[lang] += 1
            found = previous_question(case["q"], history) is not None
            detected[lang] += found
            if not found:
                missed.append(case["q"])
            for counter, turns in ((alone, []), (anchored, history)):
                vector = query_vector(embed, case["q"], turns)
                hits = search(session, case["q"], vector, limit=SEARCH_LIMIT)
                counter[lang] += any(names[p.document_id] in case["gold"] for p in hits)
    print(f"{'langue':8} cas détectés page_retrouvée_sans_historique avec")
    for lang in total:
        print(f"{lang:8} {total[lang]:3} {detected[lang]:8} {alone[lang]:6} {anchored[lang]:6}")
    sums = [sum(c.values()) for c in (total, detected, alone, anchored)]
    print(f"{'TOTAL':8} {sums[0]:3} {sums[1]:8} {sums[2]:6} {sums[3]:6}")
    print("non détectés :", " | ".join(dict.fromkeys(missed)))


if __name__ == "__main__":
    main()
