"""Scores the frozen acceptance questions: expected facts present, impossible ones not answered.

python -m scripts.rag_eval.acceptance questions bench/results/intel/held.json
python -m scripts.rag_eval.trace bench/results/intel/held.json bench/results/intel/held.jsonl
python -m scripts.rag_eval.acceptance score bench/results/intel/held.jsonl

The patterns only say that an expected fact appears; whether the rest of an answer is right is
judged by reading it against the cited page.
"""

import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent


def main(command: str, path: str) -> None:
    raw = (HERE / "acceptance.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == (HERE / "acceptance.sha256").read_text().strip()
    items = json.loads(raw)["items"]
    if command == "questions":
        turns = [[{"q": item["q"]}] for item in items]
        Path(path).write_text(json.dumps({"conversations": turns}, ensure_ascii=False), "utf-8")
        return
    rows = [json.loads(line) for line in Path(path).read_text("utf-8").splitlines()]
    assert len(rows) == len(items)
    passed, total = Counter(), Counter()
    for item, row in zip(items, rows, strict=True):
        answered = row["status"] == "answered"
        if item["refuse"]:
            ok = not answered
        else:
            replied = answered or (item["expect"] == ["\\?"] and row["status"] == "clarification")
            ok = replied and all(re.search(p, row["answer"]) for p in item["expect"])
        passed[item["cat"]] += ok
        total[item["cat"]] += 1
        if not ok:
            print("MISS", item["id"], item["cat"], item["lang"], row["status"], row.get("guard"))
    print({cat: f"{passed[cat]}/{total[cat]}" for cat in total}, sum(passed.values()), len(items))


if __name__ == "__main__":
    main(*sys.argv[1:3])
