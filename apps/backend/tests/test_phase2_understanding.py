"""Intent, programme names by sound, language, follow-ups and ranking by what was recognised."""

import uuid

import pytest

from app.schemas.chat import ChatTurn
from app.services import answering, intent
from app.services.retrieval import Passage


def user(*texts: str) -> list[ChatTurn]:
    return [ChatTurn(role="user", content=t) for t in texts]


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("المهندس بقداه؟", "fees"),
        ("b9addeh el licence ?", "fees"),
        ("w 9addeh ?", "fees"),
        ("وقداش العام؟", "fees"),
        ("وكيفاش نترشح للماستر؟", "admission"),
        ("What are the entry criteria?", "admission"),
        ("w el khedma ?", "careers"),
        ("شنية الوراق؟", "documents"),
    ],
)
def test_intent_in_several_languages(question: str, expected: str) -> None:
    assert intent.intent_of(question) == expected


@pytest.mark.parametrize(
    "question",
    [
        "نحب معلومات على الماستر",  # "information", not "fee"
        "Mechanics programme length?",
        "Quelle est la durée du programme ?",
        "قداش من عام الإجازة؟",
    ],
)
def test_not_fees_and_not_a_programme_list(question: str) -> None:
    assert intent.intent_of(question) not in ("fees", "programmes")


def test_intent_examples_are_embedded_once_per_model() -> None:
    calls: list[int] = []

    def embed(texts: list[str]) -> list[list[float]]:
        calls.append(len(texts))
        return [[1.0, 0.0]] * len(texts)

    embed.cache_key = ("test", uuid.uuid4().hex)
    intent.nearest_intent("abc", embed)
    intent.nearest_intent("def", embed)

    assert calls[-1] == 1 and sum(n > 1 for n in calls) == 1


@pytest.mark.parametrize(
    ("question", "field"),
    [
        ("famma ikhtisas mou7aseba ?", "comptabilité"),
        ("n7eb na9ra i3lemiya", "informatique"),
        ("master kanoun fi ISB", "droit"),
        ("handsa madania famma ?", "génie civil"),
        ("licence lojistic", "logistique"),
        ("نحب نقرا قانون", "droit"),
    ],
)
def test_a_programme_is_recognised_by_its_sound(question: str, field: str) -> None:
    assert intent.subject_of(question) == field


@pytest.mark.parametrize(
    "question",
    [
        "winou el medina fi IIT ?",  # city, not civil
        "el qanoun mta3 el ghiyeb ?",  # a rule, nothing about studying
        "mali nekteb w ma tjewbnich",
        "نحب نقرا في المدينة",
        "n7eb na9ra kanoun w mo7asba",  # two fields: neither is chosen
    ],
)
def test_a_sound_alone_does_not_make_a_programme(question: str) -> None:
    assert intent.subject_of(question) is None


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("Internship duration?", "en"),
        ("Scholarship opportunities", "en"),
        ("وين المكتبة؟", "derja"),
        ("الـ stage فيه شهرين؟", "derja"),
        ("القسم فيه transport؟", "derja"),
        ("win el bureau ?", "arabizi"),
        ("هل يوجد سكن جامعي فيه مطعم؟", "ar"),
        ("Frais de scolarité", "fr"),
        ("Master finance : durée ?", "fr"),
    ],
)
def test_language(text: str, language: str) -> None:
    assert answering.language_of(text) == language


def test_a_follow_up_naming_a_new_field_becomes_the_subject() -> None:
    history = user("Les débouchés du génie civil à l'IIT ?", "Et pour l'architecture ?")

    anchor = answering.previous_question("et les frais ?", history)

    assert intent.subject_of(anchor) == "architecture"


def page(title: str) -> Passage:
    return Passage(uuid.uuid4(), uuid.uuid4(), title, 1, None, None, "texte", 0.5, 0.5, None)


def test_recognised_level_and_field_move_a_page_up_without_removing_any() -> None:
    pages = [
        page("Admission"),
        page("Licence en Génie Mécanique"),
        page("Contact"),
        page("Ingénieur Génie Mécanique"),
    ]

    ranked = answering.preferred(pages, "génie mécanique", "ingenieur")

    assert ranked[0].document_title == "Ingénieur Génie Mécanique"
    assert len(ranked) == len(pages)
    assert answering.preferred(pages, None, None) == pages
