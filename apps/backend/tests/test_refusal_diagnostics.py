"""Refusals say why they happened, and say nothing of what was asked, shown or answered."""

import asyncio
import json
import logging

import pytest

from app.core.config import Settings
from app.services import answering, verification
from tests.test_reliability import passage

QUESTION = "Quels sont les frais pour Ines Ben Salah, téléphone 22 333 444 ?"
SECRET_SOURCE = "Dossier de Ines Ben Salah, née le 14/05/2007, ville Sousse."
SECRET_REPLY = "Le dossier de Ines Ben Salah est à Sousse."
SECRET_AMOUNT = "Ines Ben Salah paie 5800 dinars [1]."


def parse(content: str, question: str = QUESTION) -> answering.GroundedAnswer:
    return answering.parse_answer(content, [passage(SECRET_SOURCE)], question)


def reply(answer: str, grounded: bool = True, citations: list[int] | None = None) -> str:
    return json.dumps({"answer": answer, "grounded": grounded, "citations": citations or []})


# 1. Each unusable model output gets its own reason; the refusal itself is unchanged
@pytest.mark.parametrize(
    ("content", "reason"),
    [
        ("Voici une phrase libre sans structure.", "invalid_json"),
        (reply("Le dossier est ailleurs.", grounded=False), "ungrounded"),
        (reply("Le dossier est ailleurs sans source."), "no_citation"),
        (reply("   "), "empty_answer"),
        ("", "empty_answer"),
    ],
)
def test_an_unusable_model_output_has_a_reason_code(content: str, reason: str) -> None:
    result = parse(content)
    assert (result.status, result.guard) == ("no_evidence", reason)
    assert result.message == answering.NO_EVIDENCE[result.language]
    assert result.citations == []


def test_a_clarifying_question_and_a_greeting_are_still_not_refusals() -> None:
    question = parse(reply("Quelle formation visez-vous ?", grounded=False))
    assert (question.status, question.guard) == ("clarification", None)
    greeting = parse(reply("Bonjour !", grounded=False), "Bonjour")
    assert (greeting.status, greeting.guard) == ("smalltalk", None)


def test_a_cited_answer_is_still_answered() -> None:
    result = parse(reply("Le dossier est à Sousse [1].", citations=[1]), "Quelle ville ?")
    assert (result.status, result.guard) == ("answered", None)
    assert [c.number for c in result.citations] == [1]


def test_the_existing_check_codes_keep_their_meaning() -> None:
    raw = reply("Sept types de bourses [1].", citations=[1])
    result = answering.parse_answer(raw, [passage("Excellence, Performance.")], "Bourses ?")
    assert (result.status, result.guard) == ("no_evidence", "unsupported_claim")


def test_the_claim_judge_is_told_apart_from_the_deterministic_check(monkeypatch) -> None:
    async def judge(settings: Settings, claim: str, excerpts: str) -> bool:
        return False

    monkeypatch.setattr(verification, "judge", judge)
    source = answering.Citation(1, None, None, "MBA", 1, None, None, None)
    answered = answering.GroundedAnswer(
        "answered",
        "Les cours commencent le 1er octobre [1]",
        citations=[source],
        passages=[passage("Date limite : 1 octobre.")],
    )
    refused = asyncio.run(answering.grounded_claims(Settings(), answered))
    assert (refused.status, refused.guard) == ("no_evidence", "claim_judge")
    assert refused.message == answering.NO_EVIDENCE[refused.language]


def test_every_reason_code_fits_the_trace_column_and_names_a_stage() -> None:
    assert all(len(code) <= 30 for code in answering.REFUSAL_STAGES)
    assert {"invalid_json", "ungrounded", "no_citation", "empty_answer", "claim_judge"} <= set(
        answering.REFUSAL_STAGES
    )


@pytest.fixture(autouse=True)
def logging_on(monkeypatch) -> None:
    """Alembic's logging setup, run by the test database, disables existing loggers."""
    monkeypatch.setattr(answering.logger, "disabled", False)


# 2. What is logged: a reason, a stage, the model, counts. Never text.
def test_a_refusal_log_holds_no_question_reply_or_source_text(caplog) -> None:
    refused = parse(reply(SECRET_REPLY, grounded=False))
    settings = Settings()
    with caplog.at_level(logging.INFO, logger=answering.logger.name):
        answering.log_refusal(settings, refused)
    (line,) = [r.getMessage() for r in caplog.records if "RAG refusal" in r.getMessage()]
    assert "reason=ungrounded" in line and "stage=model_output" in line
    assert f"model={settings.ollama_model}" in line and "passages=1" in line
    for private in ("Ben Salah", "22 333 444", "14/05/2007", "Sousse", "frais", "dossier"):
        assert private not in line


def test_the_whole_refusal_path_logs_no_sensitive_text(caplog) -> None:
    with caplog.at_level(logging.DEBUG, logger="app"):
        result = parse(reply(SECRET_REPLY, grounded=False))
        answering.log_refusal(Settings(), result)
    everything = "\n".join(r.getMessage() for r in caplog.records)
    for private in ("Ben Salah", "22 333 444", "14/05/2007", "Sousse", "dossier"):
        assert private not in everything


def test_the_refusal_result_carries_no_reply_text(caplog) -> None:
    result = parse(reply(SECRET_REPLY, grounded=False))
    assert SECRET_REPLY not in result.message and result.guard == "ungrounded"
    amount = parse(reply(SECRET_AMOUNT, citations=[1]))
    assert (amount.guard, "5800" in amount.message) == ("unsupported_value", False)
    with caplog.at_level(logging.INFO, logger=answering.logger.name):
        answering.log_refusal(Settings(), amount)
    assert "5800" not in caplog.text and "reason=unsupported_value" in caplog.text
