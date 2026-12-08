"""T07: request limits on session creation, chat and staff login."""

import uuid

from fastapi.testclient import TestClient

from app.api.rate_limit import SlidingWindow
from app.core.config import get_settings
from app.main import app


def limit(**values: int) -> None:
    settings = get_settings().model_copy(update=values)
    app.dependency_overrides[get_settings] = lambda: settings


def test_the_window_refuses_then_frees_a_slot() -> None:
    window = SlidingWindow()
    assert [window.retry_after([("a", 2)], now) for now in (0.0, 1.0)] == [None, None]
    assert window.retry_after([("a", 2)], 2.0) == 58
    assert window.retry_after([("a", 2)], 60.5) is None


def test_a_refused_request_does_not_use_the_shared_quota() -> None:
    window = SlidingWindow()
    assert window.retry_after([("one", 1), ("all", 2)], 0.0) is None
    assert window.retry_after([("one", 1), ("all", 2)], 1.0) is not None
    assert window.retry_after([("two", 1), ("all", 2)], 2.0) is None


def test_session_creation_is_limited_per_address(api: TestClient) -> None:
    limit(rate_limit_sessions_per_ip=2)
    assert [api.post("/api/v1/sessions").status_code for _ in range(3)] == [201, 201, 429]
    assert int(api.post("/api/v1/sessions").headers["Retry-After"]) > 0


def test_the_global_ceiling_holds_when_the_address_changes(api: TestClient) -> None:
    limit(rate_limit_sessions_global=1)
    assert api.post("/api/v1/sessions").status_code == 201
    other = TestClient(app, client=("203.0.113.9", 5000))
    assert other.post("/api/v1/sessions").status_code == 429


def test_chat_is_limited_per_session(api: TestClient) -> None:
    limit(rate_limit_chat_per_session=1)
    api.post("/api/v1/sessions")
    body = {"conversation_id": str(uuid.uuid4()), "message": "Bonjour"}
    assert [api.post("/api/v1/chat", json=body).status_code for _ in range(2)] == [404, 429]


def test_login_attempts_are_limited(api: TestClient) -> None:
    limit(rate_limit_login_per_ip=1)
    body = {"email": "personne@example.tn", "password": "mauvais-mot-de-passe"}
    codes = [api.post("/api/v1/auth/login", json=body).status_code for _ in range(2)]
    assert codes[0] != 429 and codes[1] == 429


def test_login_is_limited_per_account_even_when_the_address_changes(api: TestClient) -> None:
    """Found behind the Next.js proxy: a client can forge the address it is counted by."""
    limit(rate_limit_login_per_account=2)
    codes = [
        TestClient(app, client=(f"203.0.113.{i}", 5000))
        .post("/api/v1/auth/login", json={"email": email, "password": "mauvais-mot-de-passe"})
        .status_code
        for i, email in enumerate(["cible@example.tn", "Cible@Example.tn", "cible@example.tn"])
    ]
    assert codes[:2] == [401, 401] and codes[2] == 429
