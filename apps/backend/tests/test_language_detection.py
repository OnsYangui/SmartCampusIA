"""T04: reply language of short Arabizi, English and Derja questions."""

import pytest

from app.services.answering import NO_EVIDENCE, REPLY_IN, language_of


@pytest.mark.parametrize(
    ("question", "language"),
    [
        # Arabizi without any digit
        ("famma kahwa fel faculté ?", "arabizi"),
        ("chnouwa lazem bech nsajel ?", "arabizi"),
        ("kifech nkallem el idara ?", "arabizi"),
        # short English
        ("Is there a library?", "en"),
        ("Where can I park?", "en"),
        ("Tell me about scholarships", "en"),
        # Tunisian Derja in Arabic script keeps its own refusal, MSA stays MSA
        ("قداش يلزم باش نسجل؟", "derja"),
        ("فما مكتبة في الجامعة؟", "derja"),
        ("هل توجد مكتبة في الجامعة؟", "ar"),
        # French must not be taken for either
        ("Y a-t-il une bibliothèque ?", "fr"),
        ("Le master data est-il ouvert aux licences ?", "fr"),
        ("Do you ou pas, les frais de la licence ?", "fr"),
        ("Comment se passe la rentrée ?", "fr"),
    ],
)
def test_language_of(question: str, language: str) -> None:
    assert language_of(question) == language
    assert language in REPLY_IN and language in NO_EVIDENCE


@pytest.mark.parametrize(
    "question",
    ["نجم نسجل في الإعلامية بعد الباك ؟", "تنجم تقلي على التسجيل ؟"],
)
def test_everyday_tunisian_verbs_mark_derja(question: str) -> None:
    assert language_of(question) == "derja"


@pytest.mark.parametrize(
    ("question", "language"),
    [
        # "and" and "for" are written onto the next word
        ("وشنوة الخدمة اللي نلقاها بعدها؟", "derja"),
        ("الإجازة في الماركتينغ لشنوة تحضرني؟", "derja"),
        ("وكيفاش التسجيل؟", "derja"),
        # the same particles in standard Arabic
        ("وما هي شروط القبول؟", "ar"),
        ("ولماذا يجب تقديم هذه الوثائق؟", "ar"),
        ("ما هي المهن التي يؤدي إليها هذا التكوين؟", "ar"),
    ],
)
def test_attached_particles(question: str, language: str) -> None:
    assert language_of(question) == language
