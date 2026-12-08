"""Conversational input, answer-type consistency."""

import asyncio
import json
import uuid

import pytest

from app.core.config import get_settings
from app.services import answering
from app.services.intent import intent_of, is_incomplete, subject_of
from app.services.knowledge import level_in
from app.services.retrieval import Passage


@pytest.mark.parametrize(
    ("text", "intent"),
    [
        ("saluuut", "greeting"),
        ("bonjoir", "greeting"),
        ("mercii beaucoup", "thanks"),
        ("à bientôt", "farewell"),
        ("d'accord, très bien", "ack"),
        ("hahaha", "laughter"),
        ("لول ههه", "laughter"),
        ("zzzz", "unclear"),
        ("...?", "unclear"),
        ("frais ?", "fees"),
        ("MBA", "other"),
        ("Quelles conditions pour entrer en master ?", "admission"),
        ("chnoua chourout el prépa", "admission"),
        ("فما إجازات في ISB؟", "programmes"),
    ],
)
def test_intent_of_informal_input(text: str, intent: str) -> None:
    assert intent_of(text) == intent


def test_an_unfinished_sentence_is_recognised() -> None:
    assert is_incomplete("j'aimerais savoir") and is_incomplete("نحب نعرف")
    assert not is_incomplete("la bibliothèque ?")


def passage(content: str) -> Passage:
    key = uuid.uuid4()
    return Passage(key, key, "Page", 1, 1, None, content, 0.9, 0.9, "https://iit.tn/x/")


def run(monkeypatch, question: str, replies: list[str], searches: list[list[Passage]]):
    asked = []

    def fake_retrieve(session, embed, query, history, intent, codes):
        asked.append(query)
        return searches[min(len(asked), len(searches)) - 1]

    async def fake_reply(*_):
        return replies.pop(0)

    monkeypatch.setattr(answering, "_retrieve", fake_retrieve)
    monkeypatch.setattr(answering, "reply", fake_reply)
    monkeypatch.setattr(answering, "official_sites", lambda *_: [])
    return asyncio.run(answering.answer(None, get_settings(), None, question)), asked


def grounded(text: str) -> str:
    return json.dumps({"answer": text, "citations": [1], "grounded": True})


def test_an_admission_answer_never_carries_a_price(monkeypatch) -> None:
    source = passage("Baccalauréat exigé. Scolarité 5800 DT.")

    result, _ = run(
        monkeypatch,
        "Quelles conditions d'admission en architecture ?",
        [grounded("Le baccalauréat est exigé [1]. La scolarité coûte 5800 DT [1].")],
        [[source]],
    )

    assert "baccalauréat" in result.message and "5800" not in result.message


def test_a_price_question_answered_without_a_price_is_refused(monkeypatch) -> None:
    source = passage("Les tarifs augmentent de 5 % par an.")

    result, _ = run(
        monkeypatch,
        "Combien coûte l'architecture ?",
        [grounded("Les tarifs augmentent de 5 % [1].")],
        [[source]],
    )

    assert result.status == "no_evidence" and "montant" in result.message


def test_a_question_back_is_a_clarification_without_sources(monkeypatch) -> None:
    result, _ = run(
        monkeypatch,
        "Quelles règles en architecture ?",
        [grounded("Voulez-vous parler du stage ou de l'examen [1] ?")],
        [[passage("Stage et examen.")]],
    )

    assert (result.status, result.citations) == ("clarification", [])


@pytest.mark.parametrize(
    ("question", "field"),
    [
        ("Where does a civil engineer work?", "génie civil"),
        ("Le métier d'ingénieur civil ?", "génie civil"),
        ("Jobs for a software engineer?", "informatique"),
        ("What does an architect do?", "architecture"),
    ],
)
def test_a_profession_names_its_own_field(question: str, field: str) -> None:
    assert subject_of(question) == field


@pytest.mark.parametrize(
    ("text", "intent"),
    [
        ("9adech licence génie civil ?", "fees"),
        ("قداش الماستر في ISB؟", "fees"),
        ("9adech modda mta3 el licence ?", "other"),
        ("قداش الماتش البارح؟", "other"),
    ],
)
def test_how_much_about_a_programme_is_a_price_question(text: str, intent: str) -> None:
    assert intent_of(text) == intent


@pytest.mark.parametrize("text", ["شروط الإجازة", "نحب ندخل لليسانس", "باش نعمل ليسانس"])
def test_the_arabic_words_for_licence_give_its_level(text: str) -> None:
    assert level_in(text) == "licence"


def test_how_much_about_an_internship_is_not_a_price_question() -> None:
    assert intent_of("el stage fel licence, 9addeh fih ?") != "fees"
