"""SA-45 — bge-m3 embeddings through Ollama: batches, dimension checks and failures."""

import json

import httpx
import pytest

from app.services import embeddings
from app.services.embeddings import EmbeddingError, EmbeddingUnavailableError, OllamaEmbedder


@pytest.fixture(autouse=True)
def no_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "RETRY_DELAYS", (0.0, 0.0))
    monkeypatch.setattr(embeddings.time, "sleep", lambda _: None)


def client(handler, dimension: int = 4, batch_size: int = 3) -> OllamaEmbedder:
    return OllamaEmbedder(
        "http://ollama.test",
        "bge-m3",
        batch_size=batch_size,
        timeout_seconds=5,
        dimension=dimension,
        transport=httpx.MockTransport(handler),
    )


def answering(dimension: int = 4, requests: list | None = None):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if requests is not None:
            requests.append(body)
        return httpx.Response(200, json={"embeddings": [[0.5] * dimension for _ in body["input"]]})

    return handler


def test_texts_are_sent_in_bounded_batches_in_order() -> None:
    requests: list[dict] = []

    vectors = client(answering(requests=requests))([f"texte {i}" for i in range(7)])

    assert len(vectors) == 7
    assert [len(r["input"]) for r in requests] == [3, 3, 1]
    assert requests[0] == {
        "model": "bge-m3",
        "input": ["texte 0", "texte 1", "texte 2"],
        "truncate": True,
    }


def test_nothing_to_embed_sends_nothing() -> None:
    requests: list[dict] = []
    assert client(answering(requests=requests))([]) == []
    assert requests == []


def test_a_wrong_dimension_is_refused() -> None:
    with pytest.raises(EmbeddingError, match="Dimension"):
        client(answering(dimension=3))(["a"])


@pytest.mark.parametrize(
    "payload",
    [
        {"embeddings": [[0.1] * 4]},
        {"embeddings": "x"},
        {"other": 1},
        {"embeddings": [[1, 2, 3, None]] * 2},
    ],
)
def test_a_broken_answer_is_refused(payload: dict) -> None:
    with pytest.raises(EmbeddingError):
        client(lambda request: httpx.Response(200, json=payload))(["a", "b"])


def test_not_a_number_is_refused() -> None:
    body = '{"embeddings": [[NaN, 0, 0, 0]]}'
    with pytest.raises(EmbeddingError):
        client(lambda request: httpx.Response(200, text=body))(["a"])


def test_an_unavailable_service_is_retried_then_reported_as_temporary() -> None:
    attempts = []

    def down(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        raise httpx.ConnectError("refused")

    with pytest.raises(EmbeddingUnavailableError, match="injoignable"):
        client(down)(["a"])
    assert len(attempts) == 3


def test_a_server_blip_is_retried_transparently() -> None:
    answers = iter([httpx.Response(503), httpx.Response(200, json={"embeddings": [[0.0] * 4]})])

    assert client(lambda request: next(answers))(["a"]) == [[0.0] * 4]


def test_a_model_not_pulled_is_temporary_and_named() -> None:
    with pytest.raises(EmbeddingUnavailableError, match="bge-m3"):
        client(lambda request: httpx.Response(404, json={"error": "model not found"}))(["a"])


def test_a_refused_request_is_permanent() -> None:
    with pytest.raises(EmbeddingError, match="400"):
        client(lambda request: httpx.Response(400, json={"error": "bad"}))(["a"])


def test_keep_alive_is_sent_when_configured() -> None:
    requests: list[dict] = []
    embedder = OllamaEmbedder(
        "http://ollama.test",
        "bge-m3",
        batch_size=3,
        timeout_seconds=5,
        dimension=4,
        transport=httpx.MockTransport(answering(requests=requests)),
        keep_alive="30m",
    )

    embedder(["a"])

    assert requests[0]["keep_alive"] == "30m"
