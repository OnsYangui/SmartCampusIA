"""Can Qwen3.5:4b answer in Tunisian? Compact development comparison, not an acceptance test.

    python -m scripts.rag_eval.derja_generation

Every variant gets the same official excerpts and goes through the production guards and claim
verifier. The language measures are word lists: they show which language came out, not whether
a Tunisian would find it natural. A blind review sheet is written for that.
"""

# ruff: noqa: SIM905  (word lists read better as text)
import asyncio
import json
import random
import re
import statistics
import time
from pathlib import Path

import httpx
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.indexing_worker import embedder
from app.schemas.chat import ChatTurn
from app.services import answering
from app.services.chat import reply

OUT = Path("bench/results/derja")

# (id, question, previous user question). Both scripts, mixed words, two follow-ups.
CASES = [
    ("a1", "شنوة هدف تكوين المهندس في الإعلامية؟", None),
    ("a2", "نجم نعمل Erasmus كي نقرا في ISB؟", None),
    ("a3", "قداش يتكلف العام في البريبا متاع IIT؟", None),
    ("a4", "كيفاش نعمل préinscription في IIT؟", None),
    ("a5", "وشنوة الخدمة اللي نلقاها بعدها؟", "نحب نقرا génie civil في IIT"),
    ("z1", "najem na3mel Erasmus ki na9ra fi ISB ?", None),
    ("z2", "kifech na3mel préinscription fi IIT ?", None),
    ("z3", "chnia el stage fi génie civil ?", None),
    ("z4", "win najem n7assen el anglais mte3i fi ISB ?", None),
    ("z5", "w chnia el khedma elli nal9aha ba3dha ?", "n7eb na9ra génie informatique fi IIT"),
]

KEEP = (
    "Garde les noms d'établissements et de formations, les nombres, les dates, les montants et "
    "les conditions exactement comme dans l'extrait, avec leur numéro [n]. N'ajoute rien."
)
DIRECT = {
    "derja": "Réponds dans la même langue que la question : arabe tunisien, en lettres arabes.",
    "arabizi": "Réponds dans la même langue que la question : tunisien en lettres latines.",
}
RULES = {
    "derja": (
        "أجب بالدارجة التونسية كيما يحكيها طالب تونسي، موش بالعربية الفصحى. استعمل: باش، تنجم، "
        "فما، متاع، يلزمك، برشا، زادة. ما تستعملش: سوف، يمكنك، يجب، الذي، التي. " + KEEP
    ),
    "arabizi": (
        "Jaweb bel tounsi ektbou b 7rouf latinia (arabizi), mouch bel français. Esta3mel: bech, "
        "tnajem, famma, mta3, yelzmek, barcha, zeda. " + KEEP
    ),
}
EXAMPLES = {
    "derja": (
        "أمثلة على الأسلوب (المحتوى متاعها ما يتنقلش):\n"
        "س: فما نادي رياضة؟ ج: إيه، فما نادي رياضة وتنجم تقيد فيه في أول العام [1].\n"
        "س: وين نلقى المكتبة؟ ج: المكتبة موجودة في الطابق الأول، وتنجم تستعملها كان عندك كارت "
        "طالب [2].\n"
        "س: لازم نجي بيدي؟ ج: لا موش لازم، تنجم تبعث المطلب متاعك en ligne [1]."
    ),
    "arabizi": (
        "Exemples mta3 el style (el contenu mte3hom ma yetna9alch):\n"
        "S: famma club sport ? J: ey, famma club sport w tnajem t9ayed fih fi awel el 3am [1].\n"
        "S: win nal9a el bibliothèque ? J: el bibliothèque fel étage louwel, w tnajem "
        "testa3melha ken 3andek carte étudiant [2].\n"
        "S: lazem nji b rou7i ? J: le mouch lazem, tnajem tab3ath el dossier mte3ek en ligne [1]."
    ),
}
ADAPT = {
    "derja": "حوّل الجواب هذا للدارجة التونسية بالحروف العربية.",
    "arabizi": "7awel el jaweb hedha lel tounsi b 7rouf latinia (arabizi).",
}
FRAME = {  # deterministic Tunisian frame around the grounded French sentences
    "derja": ("هاذا اللي لقيناه في الموقع الرسمي:", "تحب تزيد تعرف على حاجة أخرى؟"),
    "arabizi": ("Hedha elli l9inah fel site officiel:", "T7eb tzid ta3ref 7aja o5ra ?"),
}
VARIANTS = ("production", "direct", "rules", "fewshot", "adapt", "frame")

TUNISIAN = {
    "derja": set(
        "باش تنجم ينجم نجم فما متاع متاعك متاعها برشا موش توا هاذي هذي علاش كيفاش وقتاش قداش تقرا "
        "القراية زادة اللي لازمك عندك يلزمك يلزم تلقى شنوة كيما باهي الكل إيه".split()
    ),
    "arabizi": set(
        "famma tnajem najem mta3 mte3 mte3ek bech fel 3andek 3andhom lazem yelzmek chnowa chnia "
        "kifech 9addeh barcha mouch tawa zeda kima elli t9ra ta9ra hedha ey".split()
    ),
}
STANDARD = set("سوف يمكنك الذي التي حيث لذلك يجب هناك وفقا يتم ذلك عبر لدى أيضا".split())
FRENCH = set("le la les de des du est et pour vous une un dans sont avec que qui au aux".split())


def numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+", re.sub(r"\[\d+\]", " ", text)))


def language_measures(text: str, language: str) -> dict:
    body = re.sub(r"\[\d+\]|https?://\S+", " ", text)
    words = re.findall(r"\w+", body.lower())
    tunisian = sum(w in TUNISIAN[language] for w in words)
    other = STANDARD if language == "derja" else FRENCH
    foreign = sum(w in other for w in words)
    return {
        "script_ok": not answering.wrong_script(text, language),
        "tunisian_words": round(tunisian / max(len(words), 1), 3),
        "in_dialect": tunisian >= 2 and tunisian > foreign,
    }


async def adapted(settings, text: str, language: str) -> str:
    async with httpx.AsyncClient(timeout=120) as client:
        response = await client.post(
            f"{settings.ollama_base_url}/api/chat",
            json={
                "model": settings.ollama_model,
                "messages": [
                    {
                        "role": "system",
                        "content": f"{ADAPT[language]} {KEEP}\n{EXAMPLES[language]}\n"
                        "Reply with the rewritten answer only.",
                    },
                    {"role": "user", "content": text},
                ],
                "stream": False,
                "think": False,
                "options": {"temperature": 0, "num_ctx": settings.ollama_num_ctx},
                "keep_alive": settings.ollama_keep_alive,
            },
        )
    response.raise_for_status()
    return answering.plain_text(response.json()["message"]["content"]).strip()


async def excerpts(settings, engine) -> list[dict]:
    """The excerpts and instruction production would send, captured once per question."""
    real_reply, verify = answering.reply, settings.claim_verification
    captured: dict = {}

    async def capture(settings_, question, history, summary=None, context=None) -> str:
        captured.update(context=context, history=history)
        return json.dumps({"answer": "ok [1]", "grounded": True, "citations": [1]})

    answering.reply, settings.claim_verification = capture, False
    cases = []
    try:
        for name, question, before in CASES:
            captured.clear()
            history = [ChatTurn(role="user", content=before)] if before else []
            with Session(engine) as session:
                result = await answering.answer(
                    session, settings, embedder(settings), question, history
                )
            if captured:
                cases.append({"id": name, "q": question, "passages": result.passages, **captured})
            else:
                print(f"skipped {name}: answered without the model ({result.status})")
    finally:
        answering.reply, settings.claim_verification = real_reply, verify
    return cases


async def generate(settings, case: dict, variant: str) -> dict:
    question, evidence = case["q"], case["passages"]
    language = answering.language_of(question)
    current = answering.REPLY_IN[language]
    assert current in case["context"]
    instruction = {
        "production": current,
        "direct": DIRECT[language],
        "rules": RULES[language],
        "fewshot": f"{RULES[language]}\n{EXAMPLES[language]}",
        "adapt": answering.REPLY_IN["fr"],
        "frame": answering.REPLY_IN["fr"],
    }[variant]
    context = case["context"].replace(current, instruction)
    started = time.perf_counter()
    content = await reply(settings, question, list(case["history"]), None, context)
    result = answering.parse_answer(content, evidence, question)
    if result.status == "answered":
        result = await answering.grounded_claims(settings, result)
    text, kept_facts = result.message, None
    if result.status == "answered" and variant == "adapt":
        text = await adapted(settings, result.message, language)
        kept_facts = numbers(text) == numbers(result.message) and set(
            re.findall(r"\[\d+\]", text)
        ) == set(re.findall(r"\[\d+\]", result.message))
    if result.status == "answered" and variant == "frame":
        lead, end = FRAME[language]
        text = f"{lead}\n{result.message}\n{end}"
    cited = " ".join(
        evidence[int(n) - 1].content
        for n in set(re.findall(r"\[(\d+)\]", text))
        if 0 < int(n) <= len(evidence)
    )
    return {
        "id": case["id"],
        "variant": variant,
        "language": language,
        "question": question,
        "answered": result.status == "answered",
        "guard": result.guard,
        "text": text,
        "seconds": round(time.perf_counter() - started, 2),
        "citations_ok": bool(cited) and numbers(text) <= numbers(f"{cited} {question}"),
        "adaptation_kept_facts": kept_facts,
        **language_measures(text, language),
    }


def review_sheet(rows: list[dict]) -> None:
    """Answers under letters, so a reader cannot tell which variant wrote which."""
    draw = random.Random(0)
    lines = [
        "# Relecture à l'aveugle (derja et arabizi)",
        "",
        "Pour chaque réponse, noter de 1 (inacceptable) à 5 (comme un étudiant tunisien) le "
        "naturel, puis signaler toute information fausse ou ajoutée.",
    ]
    key = []
    for case in dict.fromkeys(r["id"] for r in rows):
        shown = [r for r in rows if r["id"] == case and r["answered"]]
        draw.shuffle(shown)
        if not shown:
            continue
        lines += ["", f"## {case} — {shown[0]['question']}"]
        for letter, row in zip("ABCDEF", shown, strict=False):
            lines += ["", f"**{letter}** (naturel : __ ; erreurs : __)", "", row["text"]]
            key.append(f"{case} {letter} = {row['variant']}")
    (OUT / "review.md").write_text("\n".join(lines) + "\n", "utf-8")
    (OUT / "review-key.txt").write_text("\n".join(key) + "\n", "utf-8")


async def main() -> None:
    settings = get_settings()
    url = make_url(settings.database_url)
    engine = create_engine(
        url.set(database=f"{url.database}_demo"),
        connect_args={"options": "-c default_transaction_read_only=on"},
    )
    OUT.mkdir(parents=True, exist_ok=True)
    cases = await excerpts(settings, engine)
    rows = [await generate(settings, case, v) for v in VARIANTS for case in cases]
    (OUT / "results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
    review_sheet(rows)
    print(f"cases: {len(cases)}")
    for variant in VARIANTS:
        mine = [r for r in rows if r["variant"] == variant]
        done = [r for r in mine if r["answered"]]
        print(
            f"{variant:11} answered {len(done)}/{len(mine)}"
            f" in_dialect {sum(r['in_dialect'] for r in done)}/{len(done)}"
            f" script_ok {sum(r['script_ok'] for r in done)}/{len(done)}"
            f" tunisian_share {statistics.mean([r['tunisian_words'] for r in done] or [0]):.2f}"
            f" citations_ok {sum(r['citations_ok'] for r in done)}/{len(done)}"
            f" kept_facts {sum(bool(r['adaptation_kept_facts']) for r in done)}"
            f" median_s {statistics.median(r['seconds'] for r in mine):.1f}"
            f" guards {sorted({r['guard'] for r in mine if r['guard']})}"
        )


if __name__ == "__main__":
    asyncio.run(main())
