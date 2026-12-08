"""T14 and T15: one generation at a time, and a stream that shows only verified sentences."""

import asyncio
import json
import uuid
from dataclasses import replace

from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.core.config import get_settings
from app.main import app
from app.services import answering
from app.services.chat import LLMTimeoutError
from app.services.llm_gate import Busy, LLMGate
from app.services.retrieval import Passage
from tests.factories import insert
from tests.indexing_support import fake_vector


def passage(content: str = "La licence dure 3 ans. Frais : 5800 DT.") -> Passage:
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
        source_url="https://isb.tn/guide/",
    )


def model(monkeypatch, answer: str | None, grounded: bool = True) -> None:
    body = json.dumps({"answer": answer or "", "citations": [1], "grounded": grounded})

    async def stream_reply(*_args, **_kwargs):
        if answer is None:
            raise LLMTimeoutError
        for start in range(0, len(body), 7):
            yield body[start : start + 7]

    monkeypatch.setattr(answering, "stream_reply", stream_reply)
    monkeypatch.setattr(answering, "_retrieve", lambda *_: [])
    monkeypatch.setattr(answering, "select_evidence", lambda _found: [passage()])


def events(response) -> list[tuple[str, dict]]:
    out = []
    for block in response.text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def ask(api: TestClient, conversation: str | None = None):
    conversation = conversation or api.post("/api/v1/sessions").json()["id"]
    return api.post(f"/api/v1/sessions/{conversation}/messages", json={"message": "Durée ?"})


def stored_passage(conn: Connection, catalog: dict) -> Passage:
    """A passage whose fragment exists, so the citation can be recorded."""
    user = insert(conn, "users", email="flux@test.tn", password_hash="x", role="admin")
    found = passage()
    document = insert(
        conn,
        "documents",
        institution_id=catalog["iit"],
        title="Guide",
        source_type="web_page",
        source_uri="https://isb.tn/guide/",
        content_hash="f" * 64,
        uploaded_by=user,
        version=1,
    )
    fragment = insert(
        conn,
        "document_fragments",
        document_id=document,
        institution_id=catalog["iit"],
        document_version=1,
        position=0,
        content=found.content,
        embedding=str(fake_vector(found.content)),
        is_current=True,
    )
    return replace(found, fragment_id=fragment, document_id=document)


def test_the_stream_ends_with_the_validated_answer(
    api: TestClient, conn: Connection, catalog: dict, monkeypatch
) -> None:
    model(monkeypatch, "La licence dure 3 ans [1]. Elle se prépare ensuite.")
    found_passage = stored_passage(conn, catalog)
    monkeypatch.setattr(answering, "select_evidence", lambda _found: [found_passage])

    response = ask(api)

    assert response.headers["content-type"].startswith("text/event-stream")
    assert "no-transform" in response.headers["cache-control"]
    found = events(response)
    assert [name for name, _ in found if name != "stage"] == ["final"]
    final = dict(found)["final"]
    assert (final["status"], [s["number"] for s in final["sources"]]) == ("answered", [1])
    assert conn.execute(text("SELECT count(*) FROM messages")).scalar() == 2
    assert conn.execute(text("SELECT status FROM chat_traces")).scalar() == "answered"


def test_an_invented_amount_is_never_streamed(api: TestClient, monkeypatch) -> None:
    model(monkeypatch, "Les frais sont de 9900 DT [1].")

    found = events(ask(api))

    assert "delta" not in dict(found)
    assert dict(found)["final"]["status"] == "no_evidence"


def test_a_model_failure_is_an_error_event(api: TestClient, conn: Connection, monkeypatch) -> None:
    model(monkeypatch, None)

    assert dict(events(ask(api)))["error"]["status"] == 504
    assert conn.execute(text("SELECT error FROM chat_traces")).scalar() == "timeout"


def test_the_stream_belongs_to_its_visitor_and_is_rate_limited(
    api: TestClient, monkeypatch
) -> None:
    model(monkeypatch, "Oui [1].")
    api.post("/api/v1/sessions")
    assert ask(api, str(uuid.uuid4())).status_code == 404
    settings = get_settings().model_copy(update={"rate_limit_chat_per_session": 1})
    app.dependency_overrides[get_settings] = lambda: settings
    assert ask(api, str(uuid.uuid4())).status_code == 429


def limits(**values) -> object:
    return get_settings().model_copy(update=values)


def test_generations_wait_their_turn_and_the_queue_is_bounded() -> None:
    settings = limits(llm_max_concurrent=1, llm_max_queue=1, llm_queue_timeout_seconds=5)

    async def scenario() -> tuple[int, int]:
        gate, running, peak, refused = LLMGate(), 0, 0, 0

        async def generate() -> None:
            nonlocal running, peak, refused
            try:
                async with gate.slot(settings):
                    running += 1
                    peak = max(peak, running)
                    await asyncio.sleep(0.02)
                    running -= 1
            except Busy:
                refused += 1

        await asyncio.gather(*(generate() for _ in range(4)))
        return peak, refused

    assert asyncio.run(scenario()) == (1, 2)


def test_a_full_queue_answers_503_with_a_delay(api: TestClient, monkeypatch) -> None:
    async def busy(*_args, **_kwargs):
        raise Busy

    from app.api.routes import chat as chat_route

    monkeypatch.setattr(chat_route, "answer", busy)
    conversation = api.post("/api/v1/sessions").json()["id"]

    response = api.post(
        "/api/v1/chat", json={"conversation_id": conversation, "message": "Bonjour"}
    )

    assert response.status_code == 503 and int(response.headers["Retry-After"]) > 0
