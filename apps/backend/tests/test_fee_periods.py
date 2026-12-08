"""A fee gets a period (per year, per month, total) only when the cited page writes it."""

import pytest

from app.services.answering import stated_periods

PREPA = "Critères Bac + 2ans Frais de scolarité 5800DT/2900€"


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (
            "التكلفة الإجمالية للبرنامج هي 5800 دينار [1].",
            "التكلفة للبرنامج هي 5800 دينار [1].",
        ),
        ("Les frais sont de 5800 DT par an [1].", "Les frais sont de 5800 DT [1]."),
        ("Les frais annuels sont de 5800 DT [1].", "Les frais sont de 5800 DT [1]."),
        ("The total cost is 5800 DT per year [1].", "The cost is 5800 DT [1]."),
        (
            "Les frais sont de 5800 DT. C'est le montant mensuel.",
            "Les frais sont de 5800 DT. C'est le montant.",
        ),
        ("المعاليم 5800 دينار في العام [1].", "المعاليم 5800 دينار [1]."),
        ("El frais 5800 DT fel 3am [1].", "El frais 5800 DT [1]."),
    ],
)
def test_a_period_the_page_does_not_write_is_removed(answer: str, expected: str) -> None:
    assert stated_periods(answer, [PREPA], "fees") == (expected, True)


def test_a_period_written_next_to_the_amount_is_kept() -> None:
    page = "Frais de scolarité annuels : 5800 DT"
    answer = "Les frais sont de 5800 DT par an [1]."
    assert stated_periods(answer, [page], "fees") == (answer, False)


def test_a_period_written_for_another_amount_is_not_borrowed() -> None:
    page = "Frais de dossier : 100 DT par an. " + "x " * 60 + "Scolarité 5800 DT"
    answer = "La scolarité est de 5800 DT par an."
    assert stated_periods(answer, [page], "fees") == ("La scolarité est de 5800 DT.", True)


def test_the_page_own_wording_of_nine_months_counts_as_stated() -> None:
    page = "Frais national : 776DT/9 mois"
    answer = "Frais national : 776DT/9 mois [1]."
    assert stated_periods(answer, [page], "fees") == (answer, False)


def test_an_answer_without_amount_is_left_alone() -> None:
    answer = "La formation compte 180 crédits au total et un stage chaque année."
    assert stated_periods(answer, [PREPA], "other") == (answer, False)


def test_a_sentence_not_about_money_is_left_alone() -> None:
    answer = "Les frais sont de 5800 DT. Le stage dure 3 mois au total."
    assert stated_periods(answer, [PREPA], "other") == (answer, True)
