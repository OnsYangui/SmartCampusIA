"""SA-36/37/55 — Ollama API, grounded chat endpoint and session memory, without the models."""

import asyncio
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from app.core.config import Settings
from app.schemas.chat import ChatTurn
from app.services import chat as chat_service
from app.services.replies import GREETING
from tests.indexing_support import FakeEmbedder


class StubResponse:
    def __init__(self, payload: Any) -> None:
        self.payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> Any:
        return self.payload


class StubClient:
    def __init__(
        self,
        *,
        response: StubResponse | None = None,
        error: Exception | None = None,
        **kwargs: Any,
    ) -> None:
        self.response = response
        self.error = error
        self.options = kwargs
        self.request: dict[str, Any] | None = None

    async def __aenter__(self) -> "StubClient":
        return self

    async def __aexit__(self, *_: Any) -> None:
        return None

    async def post(self, path: str, *, json: dict[str, Any]) -> StubResponse:
        self.request = {"path": path, "json": json}
        if self.error:
            raise self.error
        assert self.response is not None
        return self.response


def chat_route_module():
    """The module whose `reply` the endpoint calls (through the grounded answering service)."""
    from app.services import answering

    return answering


@pytest.fixture(autouse=True)
def fake_query_embedder():
    """No bge-m3 in these tests: questions are embedded by the deterministic fake."""
    from app.api.routes.chat import get_query_embedder
    from app.main import app

    app.dependency_overrides[get_query_embedder] = FakeEmbedder
    yield
    app.dependency_overrides.pop(get_query_embedder, None)


def mock_ollama(
    monkeypatch: pytest.MonkeyPatch,
    *,
    content: str | None = None,
    error: Exception | None = None,
) -> StubClient:
    payload = {"message": {"content": content}} if content is not None else None
    response = StubResponse(payload) if payload is not None else None
    client = StubClient(response=response, error=error)
    provider_http = SimpleNamespace(
        AsyncClient=lambda **_: client,
        Timeout=httpx.Timeout,
        TimeoutException=httpx.TimeoutException,
        HTTPError=httpx.HTTPError,
    )
    monkeypatch.setattr(chat_service, "httpx", provider_http)
    return client


def test_reply_sends_configured_ollama_request(monkeypatch: pytest.MonkeyPatch) -> None:
    clients: list[StubClient] = []

    def create_client(**kwargs: Any) -> StubClient:
        client = StubClient(response=StubResponse({"message": {"content": "Bonjour !"}}), **kwargs)
        clients.append(client)
        return client

    monkeypatch.setattr(chat_service.httpx, "AsyncClient", create_client)
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://app:secret@localhost/smartcampus",
        ollama_base_url="http://ollama.test:11434",
        ollama_model="qwen3.5:4b",
        ollama_timeout_seconds=45,
        ollama_temperature=0.2,
    )

    answer = asyncio.run(
        chat_service.reply(
            settings,
            "Bonjour",
            [ChatTurn(role="user", content="Salut"), ChatTurn(role="assistant", content="Bonjour")],
        )
    )

    assert answer == "Bonjour !"
    assert len(clients) == 1
    client = clients[0]
    assert client.options["base_url"] == "http://ollama.test:11434"
    assert client.options["timeout"].read == 45
    assert client.request is not None
    assert client.request["path"] == "/api/chat"
    body = client.request["json"]
    assert body["model"] == "qwen3.5:4b"
    assert body["stream"] is False
    assert body["options"]["temperature"] == 0.2
    assert "Never present admission rules" in body["messages"][0]["content"]
    assert body["format"] == chat_service.ANSWER_SCHEMA
    assert body["messages"][-1] == {"role": "user", "content": "Bonjour"}
    assert [message["role"] for message in body["messages"]] == [
        "system",
        "user",
        "assistant",
        "user",
    ]


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (httpx.ConnectError("unavailable"), chat_service.LLMUnavailableError),
        (httpx.ReadTimeout("slow"), chat_service.LLMTimeoutError),
    ],
)
def test_reply_maps_transport_failures(
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    expected: type[Exception],
) -> None:
    client = StubClient(error=error)
    monkeypatch.setattr(chat_service.httpx, "AsyncClient", lambda **_: client)
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://app:secret@localhost/smartcampus",
    )

    with pytest.raises(expected):
        asyncio.run(chat_service.reply(settings, "Question", []))


@pytest.mark.parametrize("payload", [{}, {"message": {"content": "  "}}, {"message": []}])
def test_reply_rejects_invalid_ollama_payloads(
    monkeypatch: pytest.MonkeyPatch, payload: Any
) -> None:
    client = StubClient(response=StubResponse(payload))
    monkeypatch.setattr(chat_service.httpx, "AsyncClient", lambda **_: client)
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://app:secret@localhost/smartcampus",
    )

    with pytest.raises(chat_service.LLMResponseError):
        asyncio.run(chat_service.reply(settings, "Question", []))


def test_a_greeting_is_answered_without_the_model(api, monkeypatch: pytest.MonkeyPatch) -> None:
    chat_route = chat_route_module()

    async def generated_answer(*_: Any) -> str:
        raise AssertionError("a greeting needs neither search nor model")

    monkeypatch.setattr(chat_route, "reply", generated_answer)
    session = api.post("/api/v1/sessions")
    conversation_id = session.json()["id"]
    response = api.post(
        "/api/v1/chat",
        json={"conversation_id": conversation_id, "message": "Bonjour"},
    )

    assert session.status_code == 201
    assert response.status_code == 200
    assert response.json() == {
        "message": GREETING["fr"],
        "model": "qwen3.5:4b",
        "status": "smalltalk",
        "sources": [],
        "citations": [],
        "passages": [],
        "tools": [],
        "confirmation": None,
    }


def test_chat_api_sends_recent_session_context(api, monkeypatch: pytest.MonkeyPatch) -> None:
    chat_route = chat_route_module()
    received: list[tuple[str, list[ChatTurn], str | None]] = []

    async def generated_answer(
        _settings: Settings,
        message: str,
        history: list[ChatTurn],
        summary: str | None,
        context: str | None = None,
    ) -> str:
        received.append((message, history, summary))
        return (
            "De quelle licence parlez-vous ?"
            if len(received) == 1
            else "Je ne peux pas vérifier sa durée officielle. Consultez l'établissement."
        )

    monkeypatch.setattr(chat_route, "reply", generated_answer)
    session = api.post("/api/v1/sessions")
    conversation_id = session.json()["id"]

    first = api.post(
        "/api/v1/chat",
        json={"conversation_id": conversation_id, "message": "Je cherche une licence."},
    )
    second = api.post(
        "/api/v1/chat",
        json={"conversation_id": conversation_id, "message": "Et sa durée ?"},
    )

    assert first.status_code == second.status_code == 200
    assert received[0] == ("Je cherche une licence.", [], None)
    assert received[1] == (
        "Et sa durée ?",
        [
            ChatTurn(role="user", content="Je cherche une licence."),
            ChatTurn(role="assistant", content="De quelle licence parlez-vous ?"),
        ],
        None,
    )


def test_chat_api_handles_an_ambiguous_question_in_french(
    api, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = mock_ollama(
        monkeypatch,
        content="À quel établissement et à quelle formation faites-vous référence ?",
    )
    conversation_id = api.post("/api/v1/sessions").json()["id"]

    response = api.post(
        "/api/v1/chat",
        json={"conversation_id": conversation_id, "message": "C'est combien ?"},
    )

    assert response.status_code == 200
    assert "À quel établissement" in response.json()["message"]
    assert client.request is not None
    last = client.request["json"]["messages"][-1]
    assert last["role"] == "user"
    assert "Aucun extrait de document officiel" in last["content"]  # empty corpus
    assert last["content"].endswith("Question de l'étudiant : C'est combien ?")


def test_chat_api_returns_uncertainty_for_unverified_administrative_facts(
    api, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = mock_ollama(
        monkeypatch,
        content=(
            "Je ne peux pas vérifier la date officielle. Consultez le site de l'établissement "
            "pour une information à jour."
        ),
    )
    conversation_id = api.post("/api/v1/sessions").json()["id"]

    response = api.post(
        "/api/v1/chat",
        json={
            "conversation_id": conversation_id,
            "message": "Quelle est la date limite officielle d'inscription ?",
        },
    )

    assert response.status_code == 200
    # The refusal shown is ours (T11), in the language of the question.
    assert response.json()["status"] == "no_evidence"
    assert response.json()["message"].startswith("Je n'ai trouvé aucune information officielle")
    assert client.request is not None
    system_prompt = client.request["json"]["messages"][0]["content"]
    assert "Never present admission rules" in system_prompt
    assert "do not guess" in system_prompt


@pytest.mark.parametrize(
    ("provider_error", "status_code"),
    [
        (httpx.ConnectError("unavailable"), 503),
        (httpx.ReadTimeout("slow"), 504),
    ],
)
def test_chat_api_maps_ollama_connection_errors_and_timeouts(
    api,
    monkeypatch: pytest.MonkeyPatch,
    provider_error: Exception,
    status_code: int,
) -> None:
    mock_ollama(monkeypatch, error=provider_error)
    conversation_id = api.post("/api/v1/sessions").json()["id"]

    response = api.post(
        "/api/v1/chat",
        json={"conversation_id": conversation_id, "message": "Quel bac pour le génie civil ?"},
    )

    assert response.status_code == status_code
    assert response.json()["message"]


def test_chat_api_rejects_another_visitors_conversation(
    api, monkeypatch: pytest.MonkeyPatch
) -> None:
    chat_route = chat_route_module()
    calls = 0

    async def generated_answer(*_: Any) -> str:
        nonlocal calls
        calls += 1
        return "Réponse"

    monkeypatch.setattr(chat_route, "reply", generated_answer)
    first_conversation = api.post("/api/v1/sessions").json()["id"]
    assert (
        api.post(
            "/api/v1/chat",
            json={"conversation_id": first_conversation, "message": "Question privée"},
        ).status_code
        == 200
    )

    api.post("/api/v1/sessions")  # replaces the browser's visitor cookie
    response = api.post(
        "/api/v1/chat",
        json={"conversation_id": first_conversation, "message": "Autre question"},
    )

    assert response.status_code == 404
    assert calls == 1


@pytest.mark.parametrize(
    ("error", "status_code"),
    [
        (chat_service.LLMUnavailableError(), 503),
        (chat_service.LLMResponseError(), 503),
        (chat_service.LLMTimeoutError(), 504),
    ],
)
def test_chat_api_returns_provider_errors(
    api, monkeypatch: pytest.MonkeyPatch, error: Exception, status_code: int
) -> None:
    chat_route = chat_route_module()

    async def failed_answer(*_: Any) -> str:
        raise error

    monkeypatch.setattr(chat_route, "reply", failed_answer)
    conversation_id = api.post("/api/v1/sessions").json()["id"]
    response = api.post(
        "/api/v1/chat",
        json={"conversation_id": conversation_id, "message": "Question"},
    )

    assert response.status_code == status_code
    assert response.json()["message"]


def test_chat_api_returns_checked_citations_and_records_them(
    api, conn, catalog, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json
    import uuid

    from sqlalchemy import text

    from tests.factories import insert
    from tests.indexing_support import fake_vector

    user = insert(conn, "users", email="citation@test.tn", password_hash="x", role="admin")
    document = insert(
        conn,
        "documents",
        institution_id=catalog["iit"],
        title="Procédure d'admission",
        source_type="web_page",
        source_uri="https://iit.tn/test/procedure-et-frais-dinscription/",
        content_hash="c" * 64,
        uploaded_by=user,
        version=2,
    )
    content = "L'admission se fait par concours sur dossier suivi d'un entretien."
    fragment = insert(
        conn,
        "document_fragments",
        document_id=document,
        institution_id=catalog["iit"],
        document_version=2,
        position=0,
        page_number=1,
        section_title="1. Procédure d'admission",
        content=content,
        embedding=str(fake_vector("procédure admission concours dossier entretien " + content)),
        is_current=True,
    )

    async def grounded(*_: Any) -> str:
        answer = "Par concours sur dossier puis entretien [1] [4]."
        return json.dumps({"answer": answer, "citations": [1, 4], "grounded": True})

    monkeypatch.setattr(chat_route_module(), "reply", grounded)
    conversation_id = api.post("/api/v1/sessions").json()["id"]
    response = api.post(
        "/api/v1/chat",
        json={
            "conversation_id": conversation_id,
            "message": "Procédure d'admission en informatique ?",
        },
    )

    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "answered"
    # A general procedure page for a named programme: the answer says where it comes from.
    assert body["message"].startswith("Par concours sur dossier puis entretien [1].\n")
    assert body["citations"] == [
        {
            "number": 1,
            "document_id": str(document),
            "document_title": "Procédure d'admission",
            "document_version": 2,
            "page_number": 1,
            "section_title": "1. Procédure d'admission",
            "source_url": "https://iit.tn/test/procedure-et-frais-dinscription/",
            "document_url": None,
        }
    ]
    assert body["sources"] == [
        {
            "number": 1,
            "label": "Procédure d'admission, v2, p. 1",
            "href": "https://iit.tn/test/procedure-et-frais-dinscription/",
        }
    ]
    assert body["passages"][0]["excerpt"] == content
    stored = (
        conn.execute(
            text(
                "SELECT c.fragment_id FROM message_citations c"
                " JOIN messages m ON m.id = c.message_id"
                " WHERE m.conversation_id = :c AND m.sender = 'assistant'"
            ),
            {"c": uuid.UUID(conversation_id)},
        )
        .scalars()
        .all()
    )
    assert stored == [fragment]


def test_a_cited_pdf_links_to_its_exact_version(
    api, conn, catalog, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json

    from tests.factories import insert
    from tests.indexing_support import fake_vector

    user = insert(conn, "users", email="pdf@test.tn", password_hash="x", role="admin")
    document = insert(
        conn,
        "documents",
        institution_id=catalog["iit"],
        title="Guide",
        source_type="pdf",
        source_uri=f"{catalog['iit']}/guide-v4.pdf",
        content_hash="e" * 64,
        uploaded_by=user,
        version=3,
    )
    insert(
        conn,
        "document_fragments",
        document_id=document,
        institution_id=catalog["iit"],
        document_version=3,
        position=0,
        page_number=2,
        content="Inscription en ligne.",
        embedding=str(fake_vector("inscription en ligne")),
        is_current=True,
    )

    async def grounded(*_: Any) -> str:
        return json.dumps({"answer": "En ligne [1].", "citations": [1], "grounded": True})

    monkeypatch.setattr(chat_route_module(), "reply", grounded)
    conversation_id = api.post("/api/v1/sessions").json()["id"]
    body = api.post(
        "/api/v1/chat",
        json={"conversation_id": conversation_id, "message": "Inscription en ligne ?"},
    ).json()

    link = f"/api/v1/sources/{document}/versions/3/file"  # the cited version, not the latest file
    assert body["citations"][0]["source_url"] is None  # never the server path of the PDF
    assert body["citations"][0]["document_url"] == link
    assert body["sources"] == [{"number": 1, "label": "Guide, v3, p. 2", "href": link}]
