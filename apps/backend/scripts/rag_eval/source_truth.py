"""Scores a trace of the source-grounded questions: facts, retrieval, citations and coverage.

python -m scripts.rag_eval.source_truth questions bench/results/manual/st.json
python -m scripts.rag_eval.trace bench/results/manual/st.json bench/results/manual/st.jsonl
python -m scripts.rag_eval.source_truth score bench/results/manual/st.jsonl
"""

import html
import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
RAW = Path("bench/results/corpus/raw")


def _visible(url: str) -> str:
    slug = url.split("//")[1].strip("/").replace("/", "__")
    raw = (RAW / f"{slug}.html").read_text("utf-8", "replace")
    raw = re.sub(r"(?is)<(script|style|noscript|svg)\b.*?</\1>", " ", raw)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", raw)).split())


def _same(a: str, b: str) -> bool:
    return a.rstrip("/") == b.rstrip("/")


def main(command: str, path: str) -> None:
    data = json.loads((HERE / "source_truth.json").read_text("utf-8"))
    facts, languages = data["facts"], data["languages"]
    if command == "questions":
        for fact in facts:  # the excerpt must really be in the collected page
            assert fact["excerpt"].lower() in _visible(fact["url"]).lower(), fact["id"]
        turns = [[{"q": q}] for fact in facts for q in fact["questions"]]
        Path(path).write_text(json.dumps({"conversations": turns}, ensure_ascii=False), "utf-8")
        print(len(turns), "questions ; extraits vérifiés dans le HTML brut")
        return
    rows = [json.loads(line) for line in Path(path).read_text("utf-8").splitlines()]
    assert len(rows) == len(facts) * len(languages)
    score, by_language = Counter(), Counter()
    for index, row in enumerate(rows):
        fact, language = facts[index // len(languages)], languages[index % len(languages)]
        cited = [url for _, url in row["cited"] if url]
        shown = [p["url"] for p in row.get("evidence", [])] + cited
        correct = bool(re.search(fact["expect"], row["answer"])) and row["status"] == "answered"
        score["fact"] += correct
        by_language[language] += correct
        score["retrieved"] += any(_same(u, fact["url"]) for u in shown if u)
        score["answered"] += row["status"] == "answered"
        score["cited"] += row["status"] == "answered" and any(_same(u, fact["url"]) for u in cited)
        if not correct:
            print(f"  {fact['id']:26} {language:8} {row['status']:13} {row['guard'] or ''}")
    total = len(rows)
    print(f"faits exacts dans la réponse  {score['fact']}/{total}")
    print(f"page attendue retrouvée       {score['retrieved']}/{total}")
    print(f"réponses citant la page       {score['cited']}/{score['answered']} répondues")
    print("faits exacts par langue      ", dict(by_language))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
