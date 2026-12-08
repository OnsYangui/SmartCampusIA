"""T08: scoring of the human review sheets."""

import pytest

from scripts.rag_eval.validation_report import score


def row(case: str, language: str = "FR", **values: str) -> dict:
    return {
        "cas": case,
        "langue": language,
        "human_exact": "oui",
        "human_langue": "oui",
        "human_invention": "non",
        "human_citation": "oui",
        "human_abstention": "ok",
    } | values


def sheet(**first: str) -> list[dict]:
    return [row("c1", "DERJA", **first), row("c2")]


def test_a_clean_review_confirms() -> None:
    assert score([sheet()], expected=2)["verdict"] == "CONFIRMÉ"


def test_one_severe_invention_from_one_reviewer_rejects() -> None:
    result = score([sheet(), sheet(human_invention=" Grave ")], expected=2)
    assert (result["verdict"], result["severe"]) == ("NON CONFIRMÉ", ["c1"])


def test_citation_and_abstention_are_counted_on_their_own() -> None:
    result = score(
        [sheet(human_citation="non"), sheet(human_abstention="refus_a_tort")], expected=2
    )
    assert result["citation"] == (1, 2)
    assert result["refus_a_tort"] == ["c1"] and result["reponse_a_tort"] == []


def test_a_row_without_citation_is_left_out_of_the_citation_rate() -> None:
    result = score([sheet(human_citation="sans_objet")], expected=2)
    assert result["citation"] == (1, 1)


def test_a_missing_or_unknown_value_never_confirms() -> None:
    missing = score([sheet(human_citation="")], expected=2)
    unknown = score([sheet(human_invention="graves")], expected=2)
    assert missing["verdict"] == unknown["verdict"] == "INCOMPLET"
    assert unknown["unknown"] == ["c1 human_invention=graves"]


def many(wrong_citations: int, wrong_decisions: int) -> list[dict]:
    rows = [row(f"c{i}", "DERJA") for i in range(20)]
    for i in range(wrong_citations):
        rows[i]["human_citation"] = "partiel"
    for i in range(wrong_decisions):
        rows[i]["human_abstention"] = "refus_a_tort"
    return rows


@pytest.mark.parametrize(
    ("citations", "decisions", "verdict"),
    [(2, 2, "CONFIRMÉ"), (3, 0, "NON CONFIRMÉ"), (0, 3, "NON CONFIRMÉ")],
)
def test_citations_and_decisions_need_90_percent(
    citations: int, decisions: int, verdict: str
) -> None:
    assert score([many(citations, decisions)], expected=20)["verdict"] == verdict
