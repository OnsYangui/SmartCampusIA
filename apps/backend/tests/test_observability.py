"""T11 and T12: official addresses in a refusal, traces without personal data, staff overview."""

import json
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.services import answering
from app.services.chat import LLMTimeoutError
from tests.factories import insert
from tests.indexing_support import fake_vector

QUESTION = "Quelle est la date limite pour mon dossier personnel à l'IIT ?"


def model(monkeypatch, content: str | None) -> None:
    async def reply(*_args, **_kwargs) -> str:
        if content is None:
            raise LLMTimeoutError
        return content

    monkeypatch.setattr(answering, "reply", reply)
    monkeypatch.setattr(answering, "_retrieve", lambda *_: [])


def ask(api: TestClient) -> dict:
    conversation = api.post("/api/v1/sessions").json()["id"]
    return api.post("/api/v1/chat", json={"conversation_id": conversation, "message": QUESTION})


def refusal() -> str:
    return json.dumps({"answer": "", "citations": [], "grounded": False})


def test_a_refusal_gives_the_catalogue_address_of_the_institution_asked_about(
    api: TestClient, conn: Connection, monkeypatch
) -> None:
    for code, site in (("IIT", "https://iit.tn"), ("ISB", "https://isb.tn")):
        conn.execute(
            text("INSERT INTO institutions (code, name, website) VALUES (:c, :c, :w)"),
            {"c": code, "w": site},
        )
    model(monkeypatch, refusal())

    message = ask(api).json()["message"]

    assert message.endswith("IIT : https://iit.tn") and "isb.tn" not in message


def test_each_question_leaves_a_trace_without_its_text(
    api: TestClient, conn: Connection, monkeypatch
) -> None:
    model(monkeypatch, refusal())
    assert ask(api).status_code == 200
    model(monkeypatch, None)
    assert ask(api).status_code == 504

    rows = conn.execute(text("SELECT * FROM chat_traces ORDER BY error NULLS FIRST")).all()
    assert [(r.status, r.error, r.language) for r in rows] == [
        ("no_evidence", None, "fr"),
        (None, "timeout", "fr"),
    ]
    assert "dossier" not in str(rows)


def sign_in(api: TestClient, conn: Connection, catalog: dict, role: str) -> None:
    from app.api.cookies import ACCESS_COOKIE
    from app.core.config import get_settings
    from app.core.security import Principal
    from app.core.tokens import create_access_token

    # The account must exist and be active: an access token alone no longer opens the API.
    institution = catalog["iit"] if role != "admin" else None
    user = insert(
        conn,
        "users",
        email=f"{uuid.uuid4()}@example.com",
        password_hash="x",
        role=role,
        institution_id=institution,
    )
    principal = Principal(user_id=user, role=role, institution_id=institution)
    api.cookies.set(ACCESS_COOKIE, create_access_token(get_settings(), principal, "sid"))


def test_the_overview_is_for_academic_staff(
    api: TestClient, conn: Connection, catalog: dict, monkeypatch
) -> None:
    model(monkeypatch, refusal())
    ask(api)
    assert api.get("/api/v1/stats/assistant").status_code == 401
    sign_in(api, conn, catalog, "interview_manager")
    assert api.get("/api/v1/stats/assistant").status_code == 403

    sign_in(api, conn, catalog, "admin")
    body = api.get("/api/v1/stats/assistant").json()

    assert body["questions"] == 1 and body["statuses"] == {"no_evidence": 1}
    assert body["errors"] == {} and body["p95_ms"] >= 0 and body["flagged_documents"] == []


def test_document_warnings_are_listed_for_staff(
    api: TestClient, conn: Connection, catalog: dict
) -> None:
    user = insert(conn, "users", email="qualite@test.tn", password_hash="x", role="admin")
    document = insert(
        conn,
        "documents",
        institution_id=catalog["iit"],
        title="Présentation",
        source_type="web_page",
        source_uri="https://iit.tn/presentation/",
        content_hash="d" * 64,
        uploaded_by=user,
        version=1,
    )
    insert(
        conn,
        "document_fragments",
        document_id=document,
        institution_id=catalog["iit"],
        document_version=1,
        position=0,
        content="Lorem ipsum dolor sit amet",
        embedding=str(fake_vector("x")),
        is_current=True,
    )
    assert api.get("/api/v1/stats/documents").status_code == 401
    sign_in(api, conn, catalog, "admin")

    body = api.get("/api/v1/stats/documents").json()

    assert [(d["title"], d["url"]) for d in body] == [
        ("Présentation", "https://iit.tn/presentation/")
    ]
    assert {"placeholder_text", "very_short"} == {i["kind"] for i in body[0]["issues"]}
