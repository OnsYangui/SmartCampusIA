"""T05: the prompt always fits the model window; rules and evidence come before old history."""

import asyncio
import json
import uuid

from app.core.config import get_settings
from app.schemas.chat import ChatTurn
from app.services import answering
from app.services.chat import MAX_ANSWER_TOKENS, SYSTEM_PROMPT, build_request, estimate_tokens
from app.services.retrieval import Passage


def passage(content: str) -> Passage:
    return Passage(
        fragment_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_title="Guide",
        document_version=1,
        page_number=1,
        section_title=None,
        content=content,
        score=0.9,
        similarity=0.9,
        source_url=None,
    )


def prompt_tokens(body: dict) -> int:
    return sum(estimate_tokens(m["content"]) for m in body["messages"])


def test_a_long_history_is_cut_from_the_oldest_side() -> None:
    settings = get_settings()
    history = [
        ChatTurn(role=("user", "assistant")[i % 2], content=f"tour{i} " + "mot " * 120)
        for i in range(12)
    ]
    body = build_request(settings, "Et les frais ?", history, None, "extrait " * 400)

    assert prompt_tokens(body) <= settings.ollama_num_ctx - MAX_ANSWER_TOKENS
    first, *kept, last = body["messages"]
    assert first["content"] == SYSTEM_PROMPT
    assert last["content"].startswith("extrait ") and "Et les frais ?" in last["content"]
    assert kept and kept[0]["role"] == "user"
    assert [m["content"] for m in kept] == [t.content for t in history[-len(kept) :]]


def test_a_short_history_is_untouched() -> None:
    history = [ChatTurn(role="user", content="Bonjour"), ChatTurn(role="assistant", content="Oui")]
    body = build_request(get_settings(), "Et les frais ?", history, None, "extrait")
    assert [m["content"] for m in body["messages"][1:-1]] == ["Bonjour", "Oui"]


def test_oversized_evidence_loses_its_lowest_ranked_passages(monkeypatch) -> None:
    settings = get_settings().model_copy(update={"ollama_num_ctx": 2048})
    passages = [passage(f"P{i} " + "5800 " * 60) for i in range(5)]
    seen = {}

    async def fake_reply(settings, question, history, summary, context):
        seen["context"] = context
        return json.dumps({"answer": "ok [1]", "citations": [1], "grounded": True})

    monkeypatch.setattr(answering, "_retrieve", lambda *_: passages)
    monkeypatch.setattr(answering, "reply", fake_reply)
    result = asyncio.run(answering.answer(None, settings, None, "Quelles règles ?"))

    assert 1 <= len(result.passages) < 5
    assert [p.content for p in result.passages] == [p.content for p in passages][
        : len(result.passages)
    ]
    body = build_request(settings, "Quelles règles ?", [], None, seen["context"])
    assert prompt_tokens(body) <= 2048 - MAX_ANSWER_TOKENS


def test_an_oversized_last_exchange_is_shortened_not_lost() -> None:
    settings = get_settings()
    history = [
        ChatTurn(role="user", content="La licence BI : " + "détail " * 280),
        ChatTurn(role="assistant", content="Elle dure 3 ans. " + "suite " * 320),
    ]
    body = build_request(settings, "Et les débouchés ?", history, None, "extrait " * 700)

    _, user, assistant, _ = body["messages"]
    assert user["content"].startswith("La licence BI : ")
    assert assistant["content"].startswith("Elle dure 3 ans. ")
    assert prompt_tokens(body) <= settings.ollama_num_ctx - MAX_ANSWER_TOKENS
