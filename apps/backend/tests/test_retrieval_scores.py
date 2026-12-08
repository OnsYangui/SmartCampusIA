"""The development retrieval scores can only stay or rise as more results are looked at."""

import random

from scripts.rag_eval.multilingual import retrieval_scores


def test_hit_and_recall_never_fall_when_k_grows() -> None:
    draw = random.Random(0)
    pages = [f"page-{n}" for n in range(12)]
    for _ in range(500):
        ranked = draw.sample(pages, draw.randint(0, 8))
        scores = retrieval_scores(ranked, set(draw.sample(pages, draw.randint(1, 5))))
        for name in ("hit", "recall"):
            assert scores[f"{name}@1"] <= scores[f"{name}@3"] <= scores[f"{name}@5"]


def test_scores_of_a_known_ranking() -> None:
    scores = retrieval_scores(["a", "x", "b"], {"a", "b"})
    assert (scores["hit@1"], scores["recall@1"], scores["recall@3"], scores["mrr"]) == (
        1,
        0.5,
        1,
        1,
    )
