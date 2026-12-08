"""Do the programme aliases hold on other spellings? Development check, not an acceptance set.

    python -m scripts.rag_eval.alias_phrasings

Compares the programme and level names of a fixed commit (BASELINE) with the current ones,
both on the current pipeline. The expected pages are the published programme pages of the
field, so no page list is written by hand. Generation is replaced by a stub: only resolution
and retrieval are measured.
"""

import ast
import asyncio
import json
import subprocess
import sys
import types

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.indexing_worker import embedder
from app.services import answering, intent, knowledge

# (question, field). Written after the aliases, with spellings they were not built from.
PHRASINGS = [
    ("نحب نعمل ميكانيكا في IIT", "génie mécanique"),
    ("chnowa fel mecanique ?", "génie mécanique"),
    ("famma i3lemya fi IIT ?", "informatique"),
    ("نحب نقرا هندسة الإعلامية", "informatique"),
    ("kifech nodkhol l génie info ?", "informatique"),
    ("فما اختصاص كهرباء؟", "génie électrique et électronique"),
    ("n7eb na9ra kahraba", "génie électrique et électronique"),
    ("chnia debouchés mta3 electronique ?", "génie électrique et électronique"),
    ("فما هندسة صناعية؟", "génie industriel"),
    ("handsa sina3iya 3andkom ?", "génie industriel"),
    ("نحب نولي مهندس معماري", "architecture"),
    ("n7eb nwalli architecte", "architecture"),
    ("famma handsa me3mariya ?", "architecture"),
    ("شنوة تقرا في المدني؟", "génie civil"),
    ("genie civile fih stage ?", "génie civil"),
    ("فما إجازة محاسبة؟", "comptabilité"),
    ("licence mohasba famma ?", "comptabilité"),
    ("n7eb na9ra compta fi ISB", "comptabilité"),
    ("نحب نقرا ماركتينغ", "marketing"),
    ("famma master markting ?", "marketing"),
    ("فما ماجستير في المالية؟", "finance"),
    ("licence finance famma fi ISB ?", "finance"),
    ("نحب نقرا قانون", "droit"),
    ("famma 9anoun fi ISB ?", "droit"),
    ("فما اختصاص لوجستيك؟", "logistique"),
    ("licence lojistik 3andkom ?", "logistique"),
    ("شنوة البريبا متاعكم؟", "cycle préparatoire"),
    ("kifech el prépa 3andkom ?", "cycle préparatoire"),
    ("فما ميكاترونيك؟", "mécatronique"),
    ("famma cyber securité ?", "cybersécurité et réseaux"),
]


# develop before the Tunisian names were added: fixed, so the comparison stays the same.
BASELINE = "7c38dc2"


def at_baseline(name: str) -> bytes:
    return subprocess.run(
        ["git", "show", f"{BASELINE}:apps/backend/app/services/{name}"],
        capture_output=True,
        check=True,
    ).stdout


def baseline_levels() -> dict[str, str]:
    for node in ast.parse(at_baseline("knowledge.py")).body:
        if isinstance(node, ast.Assign) and node.targets[0].id == "LEVELS":
            return ast.literal_eval(node.value)
    raise LookupError("LEVELS")


def baseline_intent() -> types.ModuleType:
    module = types.ModuleType("baseline_intent")
    module.__file__ = intent.__file__
    sys.modules[module.__name__] = module
    exec(compile(at_baseline("intent.py"), module.__file__, "exec"), module.__dict__)
    return module


async def retrieved(question: str, settings, engine) -> tuple[list[str], str]:
    seen: list = []
    retrieve = answering._retrieve

    def recording(*args, **kwargs):
        seen[:] = retrieve(*args, **kwargs)
        return seen

    answering._retrieve = recording
    try:
        with Session(engine) as session:
            result = await answering.answer(session, settings, embedder(settings), question)
    finally:
        answering._retrieve = retrieve
    pages = seen or result.passages
    return list(dict.fromkeys(str(p.document_id) for p in pages)), result.status


async def main() -> None:
    settings = get_settings()
    settings.claim_verification = False
    url = make_url(settings.database_url)
    engine = create_engine(
        url.set(database=f"{url.database}_demo"),
        connect_args={"options": "-c default_transaction_read_only=on"},
    )

    async def stub(*args, **kwargs) -> str:
        return json.dumps({"answer": "ok [1]", "grounded": True, "citations": [1]})

    answering.reply = stub
    old = baseline_intent()
    with Session(engine) as session:
        pages = list(knowledge.programmes(session))
    working = (answering.subject_of, intent.subject_of)
    levels = dict(knowledge.LEVELS)
    old_levels = baseline_levels()
    for name, resolve, level_map in (
        (BASELINE, old.subject_of, old_levels),
        ("current", working[1], levels),
    ):
        answering.subject_of = intent.subject_of = resolve
        knowledge.LEVELS.update(level_map)
        resolved, scored, hit1, hit5, misses = 0, 0, 0, 0, []
        for question, field in PHRASINGS:
            ok = resolve(question) == field
            resolved += ok
            if not ok:
                misses.append(f"{question} -> {resolve(question)}")
            expected = {
                str(p.passage.document_id) for p in pages if knowledge.in_field(p.name, field)
            }
            if not expected:
                continue
            ranked, _ = await retrieved(question, settings, engine)
            scored += 1
            hit1 += bool(set(ranked[:1]) & expected)
            hit5 += bool(set(ranked[:5]) & expected)
        print(
            f"{name}: resolved {resolved}/{len(PHRASINGS)}, "
            f"page found hit@1 {hit1}/{scored}, hit@5 {hit5}/{scored}"
        )
        if name == "current":
            print("unresolved:", " | ".join(misses))
    answering.subject_of, intent.subject_of = working
    knowledge.LEVELS.update(levels)


if __name__ == "__main__":
    asyncio.run(main())
