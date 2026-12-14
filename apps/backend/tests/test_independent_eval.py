"""The independent evaluation must refuse bad input and not hide a failing language group."""

from collections import Counter

import pytest

from scripts.rag_eval import independent


def test_the_template_is_balanced_and_holds_no_question() -> None:
    rows = independent.slots()

    assert 100 <= len(rows) <= 120
    assert Counter(r["langue"] for r in rows) == Counter(independent.LANGUAGES)
    assert {r["categorie"] for r in rows} == set(independent.CATEGORIES)
    assert not any(r["question"] or r["faits_attendus"] for r in rows)


def test_a_development_question_or_a_missing_fact_is_refused() -> None:
    row = independent.slots()[0] | {"question": "Une question déjà vue ?", "auteur": "a"}

    found = independent.problems([row], {independent.normal("une question déjà vue")})

    assert any("déjà utilisée" in p for p in found)
    assert any("faits_attendus" in p for p in found)


def reviewed(case: str, language: str, **marks: str) -> dict:
    return {
        "cas": case,
        "langue": language,
        "human_exact": "oui",
        "human_langue": "oui",
        "human_invention": "non",
        "human_citation": "oui",
        "human_abstention": "ok",
        "human_naturel": "4",
        "human_complet": "oui",
    } | {f"human_{k}": v for k, v in marks.items()}


def facts(rows: list[dict], expected: str = "repondre", status: str = "answered") -> dict:
    case = {"comportement": expected, "statut": status, "cite": True}
    return {r["cas"]: dict(case) for r in rows}


def tunisian(count: int = 20) -> list[dict]:
    return [
        reviewed(f"{language}{n}", language) for language in independent.EACH for n in range(count)
    ]


def test_everything_right_is_accepted_and_a_missing_row_is_not() -> None:
    rows = tunisian()

    assert independent.verdict([rows], facts(rows))["verdict"] == "ACCEPTÉ"
    more = facts(rows) | facts([{"cas": "absent"}])
    assert independent.verdict([rows], more)["verdict"] == "INCOMPLET"


def test_each_tunisian_group_has_to_pass_on_its_own() -> None:
    rows = tunisian()
    for row in rows[20:25]:  # five Arabizi answers in the wrong language
        row["human_langue"] = "partiel"

    result = independent.verdict([rows], facts(rows))

    assert result["echecs"] == ["langue ARABIZI", "réussite ARABIZI"]


def test_right_but_foreign_or_natural_but_false_is_not_a_success() -> None:
    rows = tunisian()
    for row in rows[:3]:
        row["human_langue"] = "non"  # right facts, wrong language
    for row in rows[3:5]:
        row["human_exact"], row["human_naturel"] = "non", "5"  # natural, false

    result = independent.verdict([rows], facts(rows))

    # 85 % in the right language, 90 % exact, but only 75 % both: only the combined one fails.
    assert result["echecs"] == ["réussite DERJA"]
    assert result["par_langue"]["DERJA"]["reussite"] == (15, 20)


@pytest.mark.parametrize(
    ("expected", "status", "decision"),
    [
        ("repondre", "answered", "ok"),
        ("repondre", "no_evidence", "refus_a_tort"),
        ("repondre", "clarification", "refus_a_tort"),
        ("refuser", "no_evidence", "ok"),
        ("refuser", "answered", "reponse_a_tort"),
        ("refuser", "clarification", "reponse_a_tort"),
        ("preciser", "clarification", "ok"),
        ("preciser", "no_evidence", "refus_a_tort"),
    ],
)
def test_the_status_bounds_what_a_reviewer_can_accept(expected, status, decision) -> None:
    case = {"comportement": expected, "statut": status, "cite": True}

    row = independent.ruled(reviewed("a", "FR"), case)

    assert row["human_abstention"] == decision
    assert row["human_exact"] == ("oui" if decision == "ok" else "non")


def test_an_uncited_answer_and_an_invention_are_failures() -> None:
    case = {"comportement": "repondre", "statut": "answered", "cite": False}

    row = independent.ruled(reviewed("a", "FR", citation="sans_objet", invention="mineure"), case)

    assert (row["human_citation"], row["human_exact"]) == ("non", "non")


def test_naturalness_is_reported_apart_and_required_for_tunisian_answers() -> None:
    rows = tunisian()
    result = independent.verdict([rows], facts(rows))
    assert result["naturel"]["DERJA"] == {"notes": 20, "moyenne": 4.0, "au_moins_4": 20}

    rows[0]["human_naturel"] = ""
    assert independent.verdict([rows], facts(rows))["verdict"] == "INCOMPLET"


def test_catalogue_answers_do_not_count_as_retrieval() -> None:
    blank = {"langue_reponse": "", "intention_attendue": "", "formation_attendue": ""}
    questions = [blank | {"cas": c, "sources_attendues": "u"} for c in ("a", "b")]
    record = {"langue": "fr", "intention": "", "formation": "", "garde": None, "publiees": ["p"]}
    records = [
        record | {"cas": "a", "route": "recherche", "classement": ["x", "p"], "citations": ["p"]},
        record | {"cas": "b", "route": "catalogue", "classement": ["p"], "citations": ["p"]},
    ]
    records[0]["secondes"], records[1]["secondes"] = 3.0, 0.2

    measured = independent.automatic(questions, records)

    assert measured["recherche_n"] == 1 and measured["recherche"]["mrr"] == 0.5
    assert measured["catalogue_cite_source_attendue"] == "1/1"
    assert measured["p95_s"] == 3.0
