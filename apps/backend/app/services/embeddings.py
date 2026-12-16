"""SA-45 — Embeddings of the fragments with bge-m3, served by Ollama (`/api/embed`).

bge-m3 is multilingual (French, English, Arabic, Tunisian Derja and Arabizi); production search
is dense (vector only), see `services/retrieval.py`. Texts are sent in bounded batches; every
vector is checked against the column dimension before it reaches the database. A service that
cannot be reached is a temporary failure (the synchronisation is retried later); an answer that
breaks the contract is a permanent one.
"""

import math
import time
from collections.abc import Sequence
from itertools import batched

import httpx

from app.models.documents import EMBEDDING_DIMENSION

RETRY_DELAYS = (1.0, 3.0)  # seconds between attempts of one batch


class EmbeddingUnavailableError(Exception):
    """The embedding service did not answer (down, timeout, model not pulled): retry later."""


class EmbeddingError(Exception):
    """The service answered something unusable: the synchronisation fails."""


class OllamaEmbedder:
    def __init__(
        self,
        base_url: str,
        model: str,
        *,
        batch_size: int,
        timeout_seconds: float,
        dimension: int = EMBEDDING_DIMENSION,
        transport: httpx.BaseTransport | None = None,
        keep_alive: str | None = None,
    ) -> None:
        self.model = model
        self.cache_key = (base_url, model, dimension)
        self._batch_size = batch_size
        self._dimension = dimension
        # One client for the embedder's life: a new connection costs 0.4 s, 2.3 s on Windows when
        # "localhost" tries IPv6 first, against ~25 ms for an embedding on a kept-alive connection.
        self._keep_alive = keep_alive  # Ollama unloads an idle model after 5 min otherwise
        self._client = httpx.Client(
            base_url=base_url,
            timeout=httpx.Timeout(timeout_seconds, connect=min(5.0, timeout_seconds)),
            transport=transport,
        )

    def __call__(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for batch in batched(texts, self._batch_size):
            vectors.extend(self._embed_batch(self._client, list(batch)))
        return vectors

    def _body(self, batch: list[str]) -> dict:
        body = {"model": self.model, "input": batch, "truncate": True}
        return body | {"keep_alive": self._keep_alive} if self._keep_alive else body

    def close(self) -> None:
        self._client.close()

    def _embed_batch(self, client: httpx.Client, batch: list[str]) -> list[list[float]]:
        for attempt in range(len(RETRY_DELAYS) + 1):
            try:
                response = client.post("/api/embed", json=self._body(batch))
                if response.status_code < 500 and response.status_code != 404:
                    break
                hint = f" (modèle « {self.model} » absent ?)" if response.status_code == 404 else ""
                error: Exception = EmbeddingUnavailableError(
                    f"Service d'embeddings : réponse {response.status_code}{hint}"
                )
            except httpx.HTTPError as exc:
                error = EmbeddingUnavailableError(
                    f"Service d'embeddings injoignable ({type(exc).__name__})"
                )
            if attempt < len(RETRY_DELAYS):
                time.sleep(RETRY_DELAYS[attempt])
        else:
            raise error
        if response.status_code != 200:
            raise EmbeddingError(f"Service d'embeddings : requête refusée ({response.status_code})")
        return self._check(response, len(batch))

    def _check(self, response: httpx.Response, expected: int) -> list[list[float]]:
        try:
            vectors = response.json()["embeddings"]
        except (ValueError, KeyError, TypeError) as exc:
            raise EmbeddingError("Réponse du service d'embeddings invalide") from exc
        if not isinstance(vectors, list) or len(vectors) != expected:
            raise EmbeddingError("Le service d'embeddings n'a pas renvoyé un vecteur par texte")
        for vector in vectors:
            if not isinstance(vector, list) or len(vector) != self._dimension:
                raise EmbeddingError(
                    f"Dimension inattendue : {self._dimension} attendue pour « {self.model} »"
                )
            if not all(isinstance(x, int | float) and math.isfinite(x) for x in vector):
                raise EmbeddingError("Le service d'embeddings a renvoyé des valeurs invalides")
        return vectors
