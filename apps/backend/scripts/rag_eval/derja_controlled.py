"""Controlled adaptation to Tunisian: one checked French sentence at a time, facts locked.

    python -m scripts.rag_eval.derja_controlled      (after derja_generation)

New hypothesis against the free adaptation that broke meaning: numbers, citations and French
names are replaced by placeholders the model must copy, and a sentence stays in French unless
the placeholders, the language and a meaning check all pass. Word lists measure the language,
not naturalness: a Tunisian has to read the review file.
"""

import asyncio
import json
import re
import statistics
import time

from app.core.config import get_settings
from app.services import verification
from scripts.rag_eval.derja_generation import FRAME, OUT, adapted, language_measures

# Citations, amounts and numbers, acronyms, and runs of capitalised French words.
LOCKED = re.compile(
    r"\[\d+\]|\d+(?:[.,]\d+)?\s?(?:DT|TND|€|%)?|\b[A-Z]{2,}\+?|"
    r"(?<=[\s«(])[A-ZÉ][\w'’-]+(?:\s+(?:(?:de|des|du|en|et|d')\s*)?[A-ZÉ&][\w'’-]*)*"
)


def mask(sentence: str) -> tuple[str, list[str]]:
    facts: list[str] = []

    def keep(found: re.Match) -> str:
        facts.append(found.group(0))
        return f"<{len(facts)}>"

    # "<" and ">" never occur in an answer, and the model copies them readily.
    return LOCKED.sub(keep, sentence), facts


def unmask(text: str, facts: list[str]) -> str | None:
    """None unless every placeholder came back exactly once."""
    if sorted(re.findall(r"<(\d+)>", text), key=int) != [str(n) for n in range(1, len(facts) + 1)]:
        return None
    return re.sub(r"<(\d+)>", lambda m: facts[int(m.group(1)) - 1], text)


async def sentence_in_tunisian(settings, french: str, language: str) -> tuple[str, str]:
    masked, facts = mask(french)
    out = unmask(await adapted(settings, masked, language), facts)
    if out is None:
        return french, "placeholders"
    if not language_measures(out, language)["script_ok"]:
        return french, "script"
    if not await verification.judge(settings, out, french):
        return french, "meaning"
    return out, "kept"


async def main() -> None:
    settings = get_settings()
    earlier = json.loads((OUT / "results.json").read_text("utf-8"))
    rows, outcomes = [], {}
    # The guarded French answers the earlier run framed: same excerpts, already verified.
    for row in (r for r in earlier if r["variant"] == "frame" and r["answered"]):
        french = row["text"].split("\n")[1:-1]
        started = time.perf_counter()
        parts = []
        for sentence in verification.claims("\n".join(french)):
            text, why = await sentence_in_tunisian(settings, sentence, row["language"])
            outcomes[why] = outcomes.get(why, 0) + 1
            parts.append(text)
        lead, end = FRAME[row["language"]]
        body = " ".join(parts)
        rows.append(
            {
                "id": row["id"],
                "french": " ".join(french),
                "text": f"{lead}\n{body}\n{end}",
                "extra_seconds": round(time.perf_counter() - started, 2),
                **language_measures(body, row["language"]),
            }
        )
    (OUT / "controlled.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
    print(f"answers {len(rows)}, sentences {sum(outcomes.values())}: {outcomes}")
    print(
        f"in_dialect {sum(r['in_dialect'] for r in rows)}/{len(rows)}, "
        f"median extra {statistics.median(r['extra_seconds'] for r in rows):.1f} s"
    )
    for variant in sorted({r["variant"] for r in earlier}):
        mine = [r for r in earlier if r["variant"] == variant]
        done = [r for r in mine if r["answered"]]
        print(
            f"  earlier {variant}: answered {len(done)}/{len(mine)}, "
            f"in_dialect {sum(r['in_dialect'] for r in done)}/{len(done)}, "
            f"median {statistics.median(r['seconds'] for r in mine):.1f} s"
        )


if __name__ == "__main__":
    asyncio.run(main())
