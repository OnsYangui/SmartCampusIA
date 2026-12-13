"""SA-84 — progressive sign-in: a visitor creates an account or signs in, links the
conversation to the profile with consent, and the dialogue goes on."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import Connection

from app.core.passwords import hash_password
from tests.factories import UNKNOWN_ID, insert

AUTH = "/api/v1/auth"
SESSIONS = "/api/v1/sessions"
PASSWORD = "motdepasse-test-1"


def sign_up(api: TestClient, email: str | None = None):
    email = email or f"{uuid.uuid4().hex[:8]}@example.com"
    return api.post(f"{AUTH}/register", json={"email": email, "password": PASSWORD})


def csrf(api: TestClient) -> dict[str, str]:
    return {"X-CSRF-Token": api.cookies.get("csrf_token")}


def link(api: TestClient, session_id: str):
    return api.post(f"{SESSIONS}/{session_id}/link", json={"consent": True}, headers=csrf(api))


# ---------------------------------------------------------------- creating the account


def test_register_creates_a_candidate_and_signs_in(api: TestClient) -> None:
    response = sign_up(api, "New.Visitor@Example.com")

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "new.visitor@example.com"
    assert body["role"] == "candidate"
    assert api.get(f"{AUTH}/me").json()["role"] == "candidate"


def test_register_never_creates_a_staff_account(api: TestClient) -> None:
    response = api.post(
        f"{AUTH}/register",
        json={"email": "sneaky@example.com", "password": PASSWORD, "role": "admin"},
    )

    assert response.status_code == 201
    assert response.json()["role"] == "candidate"


def test_register_rejects_an_address_already_used(api: TestClient) -> None:
    sign_up(api, "same@example.com")
    api.cookies.clear()

    assert sign_up(api, "SAME@example.com").status_code == 409


def test_register_rejects_a_short_password(api: TestClient) -> None:
    response = api.post(f"{AUTH}/register", json={"email": "a@example.com", "password": "court"})

    assert response.status_code == 422


def test_register_rejects_a_malformed_address(api: TestClient) -> None:
    response = api.post(f"{AUTH}/register", json={"email": "pas-un-email", "password": PASSWORD})

    assert response.status_code == 422


# ---------------------------------------------------------------- the dialogue goes on


def test_conversation_goes_on_after_linking(api: TestClient) -> None:
    session_id = api.post(SESSIONS).json()["id"]
    sign_up(api)

    assert link(api, session_id).status_code == 200

    # The visitor cookie is gone: the account itself now owns the conversation.
    assert api.cookies.get("sc_session") is None
    response = api.get(f"{SESSIONS}/{session_id}")
    assert response.status_code == 200
    assert response.json()["id"] == session_id


def test_sending_a_message_after_linking_needs_the_csrf_header(api: TestClient) -> None:
    session_id = api.post(SESSIONS).json()["id"]
    sign_up(api)
    link(api, session_id)
    url = f"{SESSIONS}/{session_id}/messages"

    assert api.post(url, json={"message": "Bonjour"}).status_code == 403


def test_a_linked_account_reaches_its_own_conversation_only(api: TestClient) -> None:
    session_id = api.post(SESSIONS).json()["id"]
    sign_up(api)
    link(api, session_id)

    # Past the sign-in and CSRF checks, an unknown conversation is simply not found.
    response = api.post(
        f"{SESSIONS}/{UNKNOWN_ID}/messages", json={"message": "Bonjour"}, headers=csrf(api)
    )

    assert response.status_code == 404


def test_another_candidate_cannot_read_a_linked_conversation(api: TestClient) -> None:
    first_session = api.post(SESSIONS).json()["id"]
    sign_up(api)
    link(api, first_session)

    api.cookies.clear()
    second_session = api.post(SESSIONS).json()["id"]
    sign_up(api)
    link(api, second_session)

    assert api.get(f"{SESSIONS}/{first_session}").status_code == 404


def test_a_new_account_without_conversation_is_not_a_chat_owner(api: TestClient) -> None:
    session_id = api.post(SESSIONS).json()["id"]
    api.cookies.clear()
    sign_up(api)

    assert api.get(f"{SESSIONS}/{session_id}").status_code == 401


def test_a_staff_account_does_not_own_a_conversation(api: TestClient, conn: Connection) -> None:
    session_id = api.post(SESSIONS).json()["id"]
    api.cookies.clear()
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    insert(conn, "users", email=email, password_hash=hash_password(PASSWORD), role="admin")
    api.post(f"{AUTH}/login", json={"email": email, "password": PASSWORD})

    assert api.get(f"{SESSIONS}/{session_id}").status_code == 401
