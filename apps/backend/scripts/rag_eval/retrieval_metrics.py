"""Retrieval metrics and threshold calibration (pure functions, no database, no model).

A question has `n_gold` expected (document, section) pairs. For each ranked passage the runner
gives the set of gold indexes it matches (`hits[i]`, empty if irrelevant) and the number of
relevant passages in the whole corpus (`total_relevant`, for the ideal DCG).
"""

import math
import random
import statistics
from collections.abc import Sequence

Hits = Sequence[frozenset[int]]


def hit_at_k(hits: Hits, k: int) -> float:
    return float(any(hits[:k]))


def recall_at_k(hits: Hits, n_gold: int, k: int) -> float:
    """Share of the expected sections found among the first k passages."""
    return len(set().union(*hits[:k])) / n_gold if n_gold else 0.0


def precision_at_k(hits: Hits, k: int) -> float:
    """Share of the k slots filled by a relevant passage (k, not len(hits), is the divisor)."""
    return sum(1 for h in hits[:k] if h) / k


def mrr(hits: Hits) -> float:
    return next((1 / rank for rank, h in enumerate(hits, start=1) if h), 0.0)


def ndcg_at_k(hits: Hits, total_relevant: int, k: int) -> float:
    """Binary-gain nDCG: a passage is relevant if it matches any expected section."""
    dcg = sum(1 / math.log2(rank + 1) for rank, h in enumerate(hits[:k], start=1) if h)
    ideal = sum(1 / math.log2(rank + 1) for rank in range(1, min(total_relevant, k) + 1))
    return dcg / ideal if ideal else 0.0


def question_metrics(hits: Hits, n_gold: int, total_relevant: int, ks=(1, 3, 5, 10)) -> dict:
    out = {
        "mrr": mrr(hits),
        "ndcg@5": ndcg_at_k(hits, total_relevant, 5),
        "ndcg@10": ndcg_at_k(hits, total_relevant, 10),
    }
    for k in ks:
        out[f"hit@{k}"] = hit_at_k(hits, k)
        out[f"recall@{k}"] = recall_at_k(hits, n_gold, k)
        out[f"precision@{k}"] = precision_at_k(hits, k)
    return out


def mean_by(records: list[dict], key: str, group: str | None = None) -> dict[str, float]:
    """Mean of `key` over all records and, with `group`, over each value of that field."""
    out = {"all": statistics.fmean(r[key] for r in records)} if records else {}
    if group:
        for value in sorted({r[group] for r in records}):
            out[value] = statistics.fmean(r[key] for r in records if r[group] == value)
    return out


def bootstrap_ci(values: Sequence[float], n: int = 4000, seed: int = 42) -> tuple[float, float]:
    rng = random.Random(seed)
    means = sorted(statistics.fmean(rng.choices(values, k=len(values))) for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]


def paired_bootstrap(a: Sequence[float], b: Sequence[float], n: int = 4000, seed: int = 42):
    """Mean difference a - b over the same questions, with a 95 % bootstrap interval."""
    diffs = [x - y for x, y in zip(a, b, strict=True)]
    low, high = bootstrap_ci(diffs, n, seed)
    return statistics.fmean(diffs), low, high


def calibrate_threshold(
    answerable: Sequence[float], unanswerable: Sequence[float], min_retention: float = 0.95
) -> dict:
    """Similarity cut-off from DEV scores only: the best top-1 similarity of each question.

    Keeps at least `min_retention` of the answerable questions, then rejects as many of the
    unanswerable ones as possible; among equal rejection the lowest cut-off wins (least risk of
    refusing a good question). Returns the cut-off and the dev retention / rejection.
    """
    if not answerable:
        raise ValueError("no answerable dev question")
    best = None
    for t in sorted(set(answerable) | set(unanswerable)):
        retention = sum(s >= t for s in answerable) / len(answerable)
        if retention < min_retention:
            continue
        rejection = sum(s < t for s in unanswerable) / len(unanswerable) if unanswerable else 0.0
        if best is None or rejection > best["rejection"]:
            best = {"threshold": t, "retention": retention, "rejection": rejection}
    return best | {"n_answerable": len(answerable), "n_unanswerable": len(unanswerable)}


def apply_threshold(answerable: Sequence[float], unanswerable: Sequence[float], t: float) -> dict:
    """Frozen cut-off applied to held-out scores: nothing is re-tuned here."""
    return {
        "retention": sum(s >= t for s in answerable) / len(answerable) if answerable else None,
        "rejection": sum(s < t for s in unanswerable) / len(unanswerable) if unanswerable else None,
    }
