"""Mechanical measures of a traced conversation file against its expectations.

python -m scripts.rag_eval.score <conversations.json> <trace.jsonl>

Not a judgement of truth: it checks behaviour (answer, clarify, refuse), whether the expected
page was cited, whether every cited page is an expected one, the script of the reply and latency.
"""

import json
import re
import statistics
import sys
from pathlib import Path

BEHAVIOUR = {
    "answered": "answer",
    "smalltalk": "smalltalk",
    "clarification": "clarify",
    "no_evidence": "abstain",
}


def script_ok(question: str, answer: str) -> bool:
    """Arabic question → Arabic reply; Latin question → Latin reply. French names are allowed."""

    def mostly_arabic(text: str) -> bool:
        arabic = len(re.findall(r"[؀-ۿ]", text))
        return arabic > 0.3 * len(re.findall(r"[a-zA-ZÀ-ÿ]", text))

    reply = re.sub(r"https?://\S+|«[^»]*»|(?m:^\s*[-•].*$)", "", answer)
    return mostly_arabic(question) == mostly_arabic(reply)


def main(conversations: str, trace: str) -> None:
    turns = [
        t for c in json.loads(Path(conversations).read_text("utf-8"))["conversations"] for t in c
    ]
    rows = [json.loads(line) for line in Path(trace).read_text("utf-8").splitlines()]
    assert [t["q"] for t in turns] == [r["q"] for r in rows]
    behaviour, cited, clean, language, wrong, facts, noise = [], [], [], [], [], [], []
    for turn, row in zip(turns, rows, strict=True):
        got = BEHAVIOUR[row["status"]]
        ok = got in turn["expect"].split("|")
        behaviour.append(ok)
        language.append(script_ok(turn["q"], row["answer"]))
        if pattern := turn.get("pages"):
            urls = [url for _, url in row["cited"]]
            cited.append(any(re.search(pattern, u) for u in urls))
            if urls:
                clean.append(sum(bool(re.search(pattern, u)) for u in urls) / len(urls))
        if turn.get("must") or turn.get("forbid"):
            right = bool(re.search(turn.get("must", ""), row["answer"])) and not (
                turn.get("forbid") and re.search(turn["forbid"], row["answer"])
            )
            facts.append(right)
            if not right:
                wrong.append(f"fait : {turn['q'][:60]}")
        if turn["expect"] in ("smalltalk", "clarify"):
            noise.append(not row["cited"] and "evidence" not in row)
        if not ok:
            wrong.append(f"{got} (attendu {turn['expect']}) : {turn['q'][:60]}")
    print(f"faits exigés ou interdits respectés  {sum(facts)}/{len(facts)}")
    print(f"conversation sans recherche ni citation  {sum(noise)}/{len(noise)}")
    seconds = sorted(r["seconds"] for r in rows)
    print(f"comportement attendu    {sum(behaviour)}/{len(behaviour)}")
    print(f"page attendue citée     {sum(cited)}/{len(cited)}")
    print(f"part des citations dans les pages attendues  {statistics.mean(clean or [0]):.0%}")
    print(f"écriture de la réponse  {sum(language)}/{len(language)}")
    print(f"latence médiane {statistics.median(seconds):.1f} s, max {seconds[-1]:.1f} s")
    print(*wrong, sep="\n")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
