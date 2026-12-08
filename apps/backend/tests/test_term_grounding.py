"""Names of documents and programmes must come from the excerpts, whatever the language."""

import uuid

import pytest

from app.services.guards import unsupported_terms
from app.services.retrieval import Passage


def passage(content: str, title: str = "Licence en informatique") -> Passage:
    return Passage(uuid.uuid4(), uuid.uuid4(), title, 1, 1, None, content, 0.9, 0.9, None)


EXCERPT = passage("Durée 3 ans, après le baccalauréat. Dossier : copie de la CIN, deux photos.")


@pytest.mark.parametrize(
    ("answer", "term"),
    [
        # The two errors observed with the real model on this excerpt.
        ("تحتاج إلى كشف الدرجات ونسخة من جواز السفر.", "passport"),
        ("نعم، التسجيل في دورة الإذاعة والتلفزيون متاح بعد البكالوريا.", "audiovisual"),
        ("You need a copy of your passport.", "passport"),
        ("Il s'agit d'un mastère en génie civil.", "civil_engineering"),
    ],
)
def test_a_term_the_excerpts_do_not_contain_is_reported(answer: str, term: str) -> None:
    assert term in unsupported_terms(answer, "شنوة الأوراق ؟", [EXCERPT])


@pytest.mark.parametrize(
    "answer",
    [
        "يلزمك نسخة من بطاقة التعريف الوطنية وصورتين.",
        "The bachelor's degree in computer science takes 3 years.",
        "El licence fel i3lamiya tdoum 3 snin, w yelzmek CIN.",
        "الإجازة في الإعلامية تدوم 3 سنوات.",
        "La licence en informatique dure 3 ans.",
    ],
)
def test_faithful_wording_in_any_language_passes(answer: str) -> None:
    assert unsupported_terms(answer, "Combien d'années ?", [EXCERPT]) == []


def test_a_term_asked_about_may_be_repeated() -> None:
    assert unsupported_terms("Le passeport n'est pas cité.", "Et le passeport ?", [EXCERPT]) == []


@pytest.mark.parametrize(
    "answer",
    [
        "تواصل معهم عبر البريد الإلكتروني.",  # "electronic" mail is not electronics
        "Les droits d'inscription sont à régler, vous avez droit à une réponse.",
        "تنجم تطلب مساعدة مالية.",  # financial aid is not a finance degree
        "حسب القانون يلزمك التسجيل.",
    ],
)
def test_everyday_words_are_not_programmes(answer: str) -> None:
    assert unsupported_terms(answer, "?", [EXCERPT]) == []


@pytest.mark.parametrize(
    ("answer", "term"),
    [
        ("Une licence en droit est proposée.", "law"),
        ("فما إجازة في المالية.", "finance"),
        ("هندسة الإلكترونيك متوفرة.", "electrical"),
    ],
)
def test_the_programmes_are_still_recognised(answer: str, term: str) -> None:
    assert unsupported_terms(answer, "?", [EXCERPT]) == [term]
