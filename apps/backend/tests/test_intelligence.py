"""Claim verification, programme comparisons and orientation (no model: the judge is replaced)."""

import asyncio

from app.core.config import Settings
from app.services import answering, verification
from app.services.intent import compared_sides, intent_of
from tests.test_reliability import passage


def result(message: str) -> answering.GroundedAnswer:
    source = answering.Citation(1, None, None, "MBA", 1, None, None, None)
    return answering.GroundedAnswer(
        "answered", message, citations=[source], passages=[passage("Date limite : 1 octobre.")]
    )


def checked(monkeypatch, message: str) -> answering.GroundedAnswer:
    async def judge(settings: Settings, claim: str, excerpts: str) -> bool:
        return "commencent" not in claim

    monkeypatch.setattr(verification, "judge", judge)
    return asyncio.run(answering.grounded_claims(Settings(), result(message)))


def test_only_the_unsupported_sentence_is_removed(monkeypatch) -> None:
    kept = checked(
        monkeypatch,
        "La date limite d'inscription est le 1er octobre [1]. Les cours commencent ce jour [1].",
    )

    assert kept.message == "La date limite d'inscription est le 1er octobre [1]."
    assert (kept.status, kept.guard) == ("answered", "claims_removed")


def test_an_answer_with_no_supported_sentence_is_refused(monkeypatch) -> None:
    refused = checked(monkeypatch, "Voici la date :\n- Les cours commencent le 1er octobre [1]")

    assert (refused.status, refused.citations) == ("no_evidence", [])


def test_two_programmes_are_compared_side_by_side_but_two_schools_are_not() -> None:
    assert compared_sides("Compare la licence Big Data et la licence cybersécurité") == (
        "la licence Big Data",
        "la licence cybersécurité",
    )
    assert compared_sides("شنوة الفرق بين الهندسة الميكانيكية والهندسة الصناعية؟")
    assert compared_sides("What is the difference between IIT and ISB?") is None
    assert intent_of("IIT wala ISB 5ir ?") == "comparison"


def test_advice_is_recognised_in_every_language() -> None:
    for question in (
        "Que me conseilles-tu ?",
        "Which programme would suit me?",
        "نحب نولي محامي، شنوة نقرا؟",
        "chnowa tansa7ni ?",
    ):
        assert intent_of(question) == "orientation", question


def test_a_list_item_naming_its_page_is_not_judged(monkeypatch) -> None:
    assert verification.names_its_source(
        "- Licence Business Economics [1]", "Licence Business Economics"
    )
    assert not verification.names_its_source(
        "- Licence en anglais [1]", "Licence Business Economics"
    )


def test_a_sentence_is_not_cut_after_a_citation_in_its_middle() -> None:
    text = "La licence BA [2] and Big Data [4] are options. Une autre [1]."

    assert verification.claims(text) == [
        "La licence BA [2] and Big Data [4] are options.",
        "Une autre [1].",
    ]


def test_a_fee_period_is_not_offered_as_a_duration() -> None:
    assert answering._FEE_PERIOD.sub("", "Frais national 556DT/9 mois* Contact") == (
        "Frais national 556DT Contact"
    )


def test_a_profile_with_a_wish_to_study_asks_for_advice() -> None:
    assert intent_of("3andi bac lettres, chnowa najem na9ra 3andkom ?") == "orientation"


def test_markdown_and_html_entities_are_not_shown() -> None:
    assert answering.plain_text("**Réseaux &amp; sécurité**\n* un") == "Réseaux & sécurité\n- un"


def test_one_wrong_figure_removes_its_sentence_not_the_answer() -> None:
    evidence = [passage("La formation totalise 180 crédits et débute en septembre.")]
    raw = (
        '{"answer": "La formation débute en septembre [1]. Elle compte 180 heures [1].", '
        '"citations": [1], "grounded": true}'
    )

    result = answering.parse_answer(raw, evidence, "Quand débute la formation ?")

    assert (result.status, result.message) == ("answered", "La formation débute en septembre [1].")


def test_a_report_of_missing_information_is_not_judged() -> None:
    assert not verification.is_checked("- Durée : non précisée dans l'extrait.")
    assert verification.is_checked("- Durée : deux semestres, soit une année universitaire.")
