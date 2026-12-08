"""Quantities, durations, negations and the kind of question (general rules, new examples)."""

import pytest

from app.services import answering
from app.services.guards import unsupported_claims
from app.services.intent import intent_of
from tests.test_reliability import passage


@pytest.mark.parametrize(
    "question",
    [
        "Combien de crédits faut-il pour valider le mastère finance ?",
        "How many hours does the licence marketing include?",
        "قداش من رصيد في ماجستير التدقيق؟",
        "9adech men semestre fiha el licence droit ?",
        "Combien de matières en première année de licence ?",
    ],
)
def test_counting_something_else_than_money_is_not_a_fee_question(question: str) -> None:
    assert intent_of(question) != "fees"


@pytest.mark.parametrize(
    "question",
    ["9adech el licence marketing ?", "Combien coûte le mastère finance ?", "قداش معاليم الماستر؟"],
)
def test_a_price_is_still_a_fee_question(question: str) -> None:
    assert intent_of(question) == "fees"


@pytest.mark.parametrize(
    ("answer", "source"),
    [
        ("La formation dure 1 an.", "La formation se déroule sur une année universitaire."),
        ("The internship lasts 1 month.", "Un stage d'un mois est prévu."),
        ("مدة التربص شهر واحد.", "Un stage de 1 mois."),
        ("el formation 3amin.", "La formation dure deux ans."),
        ("Le diplôme ne garantit pas un emploi.", "Le diplôme prépare à l'emploi."),
        ("Sans garantie d'admission au concours.", "La réussite reste soumise aux épreuves."),
        ("The degree does not guarantee a job.", "Graduates enter the job market."),
        ("الشهادة لا تضمن الحصول على عمل.", "La formation prépare à l'emploi."),
        ("La formation n'est pas gratuite.", "Les frais sont de 500 DT."),
    ],
)
def test_the_same_fact_or_a_negation_is_not_an_unsupported_claim(answer: str, source: str) -> None:
    assert unsupported_claims(answer, "", [passage(source)]) == []


@pytest.mark.parametrize(
    ("answer", "source"),
    [
        ("L'emploi est garanti.", "Le diplôme ne garantit pas un emploi."),
        ("The formation is free.", "La formation n'est pas gratuite."),
        ("La formation dure 1 an.", "La formation dure trois ans."),
        ("Elle compte 180 heures.", "Elle totalise 180 crédits."),
    ],
)
def test_a_reversed_or_different_fact_is_still_caught(answer: str, source: str) -> None:
    assert unsupported_claims(answer, "", [passage(source)])


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Après ma licence en finance, quel mastère continuer ?", "orientation"),
        ("ba3d el licence nheb nekhdem fel banque, chnowa nkammel ?", "orientation"),
        ("بعد الإجازة نحب نكمل قراية، شنوة الخيارات؟", "orientation"),
        ("I want to specialise after my bachelor, what can I study next?", "orientation"),
        ("Quels sont les débouchés après la licence finance ?", "careers"),
        ("Quelles sont les conditions pour continuer en mastère finance ?", "admission"),
        ("Combien coûte le mastère après la licence ?", "fees"),
    ],
)
def test_further_study_admission_and_careers_are_told_apart(question: str, expected: str) -> None:
    assert intent_of(question) == expected


def test_semesters_listed_in_a_syllabus_support_their_count() -> None:
    syllabus = passage("Semestre 1 Audit Semestre 2 Fiscalité Semestre 3 Droit Semestre 4 Stage")

    assert unsupported_claims("Le mastère compte 4 semestres.", "", [syllabus]) == []
    assert unsupported_claims("Le mastère compte 6 semestres.", "", [syllabus])


def test_asking_who_is_responsible_is_not_asking_who_the_assistant_is() -> None:
    assert intent_of("Qui est le responsable de la licence marketing ?") != "capability"
    assert intent_of("Qui es-tu ?") == "capability"


def test_an_amount_nobody_asked_for_is_left_out() -> None:
    source = answering.Citation(1, None, None, "Architecture", 1, None, None, None)
    result = answering.GroundedAnswer(
        "answered", "La formation dure six ans. Les frais sont de 776 DT.", citations=[source]
    )

    kept = answering.consistent(result, "other", "Combien d'années dure l'architecture ?")

    assert kept.message == "La formation dure six ans."
    assert answering.consistent(result, "other", "Y a-t-il une bourse ?").message == result.message


def test_asking_for_a_person_does_not_list_programmes() -> None:
    assert intent_of("Qui dirige la formation marketing ?") == "other"
    assert intent_of("Quelles formations proposez-vous ?") == "programmes"
