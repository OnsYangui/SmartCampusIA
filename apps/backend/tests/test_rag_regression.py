"""T18: a short golden set (citation, abstention, language) replayed without a model or a GPU.

Model replies are written by hand: this guards the processing around the model, not the model.
"""

import asyncio
import json
import uuid

import pytest

from app.core.config import get_settings
from app.services import answering
from app.services.answering import NO_EVIDENCE
from app.services.retrieval import Passage

EXCERPT = "Licence Business Intelligence à l'ISB : 3 ans, 180 crédits. Frais : 5800 DT."
QUESTIONS = {
    "fr": "Combien de temps dure la licence ?",
    "en": "How long is the bachelor degree?",
    "ar": "كم تدوم الإجازة؟",
    "derja": "قداش تدوم الليسانس متاعكم؟",
    "arabizi": "9addech tdoum el licence ?",
}


def run(monkeypatch, question: str, answer: str, grounded: bool):
    found = Passage(
        fragment_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_title="Licence BI",
        document_version=1,
        page_number=1,
        section_title=None,
        content=EXCERPT,
        score=0.9,
        similarity=0.9,
        source_url=None,
    )
    seen = {}

    async def reply(_settings, _question, _history, _summary, context):
        seen["context"] = context
        citations = [1] if grounded else []
        return json.dumps({"answer": answer, "citations": citations, "grounded": grounded})

    monkeypatch.setattr(answering, "reply", reply)
    monkeypatch.setattr(answering, "_retrieve", lambda *_: [found])
    result = asyncio.run(answering.answer(None, get_settings(), None, question))
    return result, seen["context"]


@pytest.mark.parametrize(("language", "question"), QUESTIONS.items())
def test_a_supported_answer_is_cited_in_the_language_of_the_question(
    monkeypatch, language: str, question: str
) -> None:
    result, context = run(monkeypatch, question, "3 ans, 180 crédits [1].", grounded=True)

    assert (result.status, result.language) == ("answered", language)
    assert [c.number for c in result.citations] == [1]
    assert context.endswith(answering.REPLY_IN[language])


@pytest.mark.parametrize(("language", "question"), QUESTIONS.items())
@pytest.mark.parametrize(
    ("answer", "grounded"),
    [("", False), ("Je pense que oui.", False), ("Les frais sont de 9900 DT [1].", True)],
)
def test_an_unsupported_answer_is_refused_in_the_language_of_the_question(
    monkeypatch, language: str, question: str, answer: str, grounded: bool
) -> None:
    result, _ = run(monkeypatch, question, answer, grounded)

    assert (result.status, result.message) == ("no_evidence", NO_EVIDENCE[language])
    assert result.citations == []
