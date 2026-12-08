import math

from scripts.rag_eval.retrieval_metrics import (
    apply_threshold,
    calibrate_threshold,
    ndcg_at_k,
    paired_bootstrap,
    question_metrics,
)

HIT0, HIT1, NONE = frozenset({0}), frozenset({1}), frozenset()


def test_ranking_metrics_on_a_known_ranking() -> None:
    hits = [NONE, HIT0, NONE, HIT1, NONE]  # two gold sections found, at ranks 2 and 4
    m = question_metrics(hits, n_gold=2, total_relevant=3)
    assert m["mrr"] == 0.5 and m["hit@1"] == 0.0 and m["hit@3"] == 1.0
    assert m["recall@3"] == 0.5 and m["recall@5"] == 1.0 and m["precision@5"] == 0.4
    ideal = 1 + 1 / math.log2(3) + 1 / math.log2(4)
    assert math.isclose(m["ndcg@5"], (1 / math.log2(3) + 1 / math.log2(5)) / ideal)
    assert ndcg_at_k([NONE] * 5, 3, 5) == 0.0


def test_threshold_is_calibrated_on_dev_and_applied_unchanged() -> None:
    dev_pos = [0.5, 0.6, 0.7, 0.8, 0.9]
    dev_neg = [0.2, 0.3, 0.55]
    cal = calibrate_threshold(dev_pos, dev_neg, min_retention=0.8)
    assert cal["threshold"] == 0.6 and cal["retention"] == 0.8 and cal["rejection"] == 1.0
    held = apply_threshold([0.55, 0.9], [0.1, 0.7], cal["threshold"])
    assert held == {"retention": 0.5, "rejection": 0.5}


def test_paired_bootstrap_detects_a_consistent_gain() -> None:
    mean, low, high = paired_bootstrap([1.0] * 30, [0.5] * 30)
    assert mean == 0.5 and low == high == 0.5
