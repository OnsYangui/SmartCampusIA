"""Tunisian Arabic and Arabizi names of programmes and levels resolve to the French ones."""

import pytest

from app.services.intent import subject_of
from app.services.knowledge import level_in


@pytest.mark.parametrize(
    ("question", "subject"),
    [
        ("قداش يتكلف العام في البريبا؟", "cycle préparatoire"),
        ("نحب نقرا معمار", "architecture"),
        ("فما هندسة معمارية؟", "architecture"),
        ("n7eb na9ra mi3mar", "architecture"),
        ("فما ماستر في قانون الأعمال؟", "droit"),
        ("9addeh el mekanik ?", "génie mécanique"),
        ("licence informatik", "informatique"),
        ("nheb na9ra i3lamia", "informatique"),
        ("نحب نقرا اعلاميه", "informatique"),
        ("genie mdani fih stage ?", "génie civil"),
        ("فما إجازة في السمعي البصري؟", "audiovisuel"),
    ],
)
def test_a_tunisian_programme_name_is_recognised(question: str, subject: str) -> None:
    assert subject_of(question) == subject


@pytest.mark.parametrize(
    ("question", "level"),
    [
        ("kifech nwalli mouhandes ?", "ingenieur"),
        ("famma ijaza fi marketing ?", "licence"),
        ("قداش البريبا؟", "prepa"),
    ],
)
def test_a_tunisian_level_name_is_recognised(question: str, level: str) -> None:
    assert level_in(question) == level


@pytest.mark.parametrize(
    "question",
    [
        "el wadh3iya el maliya mta3i s3iba",  # a money problem, not the finance programme
        "شنوة القانوني في الغياب؟",  # "what is allowed", not the law programme
        "chnowa el 9anoun dakhli ?",  # internal rules
    ],
)
def test_an_everyday_word_is_not_taken_for_a_programme(question: str) -> None:
    assert subject_of(question) is None


@pytest.mark.parametrize(
    ("question", "subject"),
    [
        ("chnowa fel mecanique ?", "génie mécanique"),
        ("famma genie industriel ?", "génie industriel"),
    ],
)
def test_french_typed_without_accents_is_recognised(question: str, subject: str) -> None:
    assert subject_of(question) == subject
