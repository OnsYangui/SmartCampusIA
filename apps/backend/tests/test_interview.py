"""SA-79 — Interactive interview: the agent chooses the questions, the candidate answers them."""

import json
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.api.security import Principal, get_principal
from app.core.config import Settings
from app.main import app
from app.services import interview as service
from app.services.chat import LLMTimeoutError, LLMUnavailableError
from app.services.llm_gate import Busy
from tests.factories import UNKNOWN_ID, insert

URL = "/api/v1/interviews"
NOW = datetime.now(UTC)


@pytest.fixture
def login() -> Iterator[Callable[..., None]]:
    def as_user(user: uuid.UUID, role: str) -> None:
        principal = Principal(user_id=user, role=role, institution_id=None)
        app.dependency_overrides[get_principal] = lambda: principal

    yield as_user
    app.dependency_overrides.pop(get_principal, None)


@pytest.fixture
def world(conn: Connection, catalog) -> dict[str, uuid.UUID]:
    """Three candidates of the IIT: two ready for the interview, one not yet."""
    ids = dict(catalog)
    campaign = insert(
        conn,
        "admission_campaigns",
        institution_id=catalog["iit"],
        name="Admissions IIT",
        academic_year="2026-2027",
        starts_on="2026-06-01",
        ends_on="2027-06-30",
        status="open",
    )

    def candidate(name: str, program: str, status: str = "ORIENTATION_VALIDEE") -> None:
        ids[f"user_{name}"] = insert(
            conn,
            "users",
            email=f"{uuid.uuid4()}@example.com",
            password_hash="x",
            role="candidate",
        )
        person = insert(
            conn,
            "candidates",
            user_id=ids[f"user_{name}"],
            session_id_hash=uuid.uuid4().hex * 2,
            first_name=name.title(),
            last_name="Exemple",
        )
        consent = insert(conn, "consents", candidate_id=person, text_version="v1", accepted_at=NOW)
        ids[f"app_{name}"] = insert(
            conn,
            "applications",
            candidate_id=person,
            program_id=catalog[program],
            campaign_id=campaign,
            consent_id=consent,
            status=status,
            submitted_at=NOW,
        )

    candidate("ines", "info")
    candidate("mehdi", "genie")
    candidate("nour", "info", status="PREINSCRIT")
    return ids


@pytest.fixture
def candidate(api: TestClient, login, world) -> TestClient:
    """The API as Ines, a candidate whose orientation is validated."""
    login(world["user_ines"], "candidate")
    return api


def question(conn: Connection, program: uuid.UUID, **values) -> uuid.UUID:
    defaults = {
        "text": "Expliquez la différence entre une liste et un tableau.",
        "reference_answer": "Un tableau a une taille fixe ; une liste s'adapte.",
        "status": "published",
    }
    return insert(conn, "interview_questions", program_id=program, **defaults | values)


@pytest.fixture
def bank(conn: Connection, catalog) -> list[uuid.UUID]:
    """Four published questions of the IIT computer-science programme, easy to hard."""
    return [
        question(
            conn,
            catalog["info"],
            text=f"Question {n} ?",
            topic=f"Thème {n}",
            difficulty=difficulty,
        )
        for n, difficulty in enumerate(["easy", "easy", "medium", "hard"], start=1)
    ]


def fake_agent(
    monkeypatch: pytest.MonkeyPatch,
    *,
    answer: list[uuid.UUID] | None = None,
    raw: str | None = None,
    error: Exception | None = None,
) -> list[dict]:
    """Replaces the model call and records it.

    By default it returns the bank, capped at the requested count; `answer` forces the choice,
    `raw` returns an arbitrary body and `error` makes the call fail.
    """
    calls: list[dict] = []

    async def ask_model(settings: Settings, bank: list, count: int) -> str:
        calls.append({"bank": [q.id for q in bank], "count": count})
        if error is not None:
            raise error
        if raw is not None:
            return raw
        ids = [q.id for q in bank][:count] if answer is None else answer
        return json.dumps({"question_ids": [str(i) for i in ids]})

    monkeypatch.setattr(service, "ask_model", ask_model)
    return calls


def start(client: TestClient, application: uuid.UUID):
    return client.post(URL, json={"application_id": str(application)})


def stored_questions(conn: Connection, application: uuid.UUID) -> list[uuid.UUID]:
    return conn.execute(
        text("SELECT question_ids FROM interview_sessions WHERE application_id = :a"),
        {"a": application},
    ).scalar_one()


# The agent chooses the questions
def test_starting_the_interview_asks_the_agent_to_choose_the_questions(
    candidate: TestClient, world, bank, conn: Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    chosen = bank[::-1]  # the order the agent asked for, never the bank's own order
    calls = fake_agent(monkeypatch, answer=chosen)

    response = start(candidate, world["app_ines"])

    body = response.json()
    assert response.status_code == 201, response.text
    assert body["status"] == "in_progress"
    assert body["progress"] == {"answered": 0, "total": len(chosen)}
    assert body["question"]["id"] == str(chosen[0])
    assert body["question"]["position"] == 1
    assert len(calls) == 1
    assert sorted(calls[0]["bank"]) == sorted(bank)
    assert stored_questions(conn, world["app_ines"]) == chosen


def test_the_agent_sees_only_the_published_questions_of_the_programme(
    candidate: TestClient, world, bank, conn: Connection, catalog, monkeypatch: pytest.MonkeyPatch
) -> None:
    question(conn, catalog["info"], text="Un brouillon ?", status="draft")
    question(conn, catalog["info"], text="Une archivée ?", status="archived", is_active=False)
    question(conn, catalog["prepa"], text="Une question d'une autre formation ?")
    calls = fake_agent(monkeypatch)

    start(candidate, world["app_ines"])

    assert sorted(calls[0]["bank"]) == sorted(bank)


def test_resuming_an_interview_never_calls_the_agent_again(
    candidate: TestClient, world, bank, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = fake_agent(monkeypatch, answer=bank[:2])

    first = start(candidate, world["app_ines"])
    second = start(candidate, world["app_ines"])

    assert first.status_code == 201, first.text
    assert second.status_code == 200, second.text
    assert second.json()["id"] == first.json()["id"]
    assert len(calls) == 1


# When the agent cannot answer
@pytest.mark.parametrize(
    "raw",
    ["pas du json", json.dumps({"questions": []}), json.dumps({"question_ids": []})],
)
def test_an_unusable_answer_gives_503_and_starts_nothing(
    candidate: TestClient, world, bank, conn: Connection, monkeypatch: pytest.MonkeyPatch, raw: str
) -> None:
    fake_agent(monkeypatch, raw=raw)

    response = start(candidate, world["app_ines"])

    assert response.status_code == 503
    assert conn.execute(text("SELECT count(*) FROM interview_sessions")).scalar_one() == 0


@pytest.mark.parametrize("error", [LLMUnavailableError(), LLMTimeoutError(), Busy()])
def test_a_model_that_does_not_answer_gives_503(
    candidate: TestClient,
    world,
    bank,
    conn: Connection,
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
) -> None:
    fake_agent(monkeypatch, error=error)

    response = start(candidate, world["app_ines"])

    assert response.status_code == 503
    assert conn.execute(text("SELECT count(*) FROM interview_sessions")).scalar_one() == 0


def test_an_identifier_outside_the_bank_is_dropped(
    candidate: TestClient, world, bank, conn: Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    answer = [bank[0], uuid.uuid4(), bank[1], bank[0]]  # unknown id and a duplicate
    fake_agent(monkeypatch, answer=answer)

    start(candidate, world["app_ines"])

    assert stored_questions(conn, world["app_ines"]) == [bank[0], bank[1]]


# Preconditions
def test_an_application_without_published_questions_is_refused(
    candidate: TestClient, world, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = fake_agent(monkeypatch)

    response = start(candidate, world["app_ines"])

    assert response.status_code == 409
    assert calls == []


def test_the_interview_opens_only_once_the_orientation_is_validated(
    api: TestClient, login, world, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = fake_agent(monkeypatch)
    login(world["user_nour"], "candidate")

    response = start(api, world["app_nour"])

    assert response.status_code == 409
    assert calls == []


# Answering
def test_the_candidate_answers_every_question_to_the_end(
    candidate: TestClient, world, bank, conn: Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_agent(monkeypatch, answer=bank[:3])
    interview = start(candidate, world["app_ines"]).json()

    while interview["status"] == "in_progress":
        current = interview["question"]
        interview = candidate.post(
            f"{URL}/{interview['id']}/answers",
            json={"question_id": current["id"], "answer": f"Réponse {current['position']}"},
        ).json()

    assert interview["status"] == "completed"
    assert interview["progress"] == {"answered": 3, "total": 3}
    assert interview["question"] is None
    assert interview["completed_at"] is not None
    answers = (
        conn.execute(
            text(
                "SELECT question_id FROM interview_answers WHERE session_id = :s ORDER BY position"
            ),
            {"s": interview["id"]},
        )
        .scalars()
        .all()
    )
    assert answers == bank[:3]
    # Coming back shows the completed interview, without a question.
    current = candidate.get(URL + "/current", params={"application_id": str(world["app_ines"])})
    assert current.status_code == 200
    assert current.json()["status"] == "completed"
    assert current.json()["question"] is None


def test_a_completed_interview_cannot_be_taken_again(
    candidate: TestClient, world, bank, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = fake_agent(monkeypatch, answer=bank[:1])
    interview = start(candidate, world["app_ines"]).json()
    candidate.post(
        f"{URL}/{interview['id']}/answers",
        json={"question_id": interview["question"]["id"], "answer": "Ma réponse"},
    )

    again = start(candidate, world["app_ines"])

    assert again.status_code == 409
    assert len(calls) == 1  # the agent is not asked again


def test_a_new_interview_can_start_after_an_abandon(
    candidate: TestClient, world, bank, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_agent(monkeypatch, answer=bank[:2])
    first = start(candidate, world["app_ines"]).json()
    candidate.post(f"{URL}/{first['id']}/abandon")

    current = candidate.get(URL + "/current", params={"application_id": str(world["app_ines"])})
    second = start(candidate, world["app_ines"])

    assert current.status_code == 404
    assert second.status_code == 201
    assert second.json()["id"] != first["id"]


def test_a_question_that_is_no_longer_current_is_refused(
    candidate: TestClient, world, bank, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_agent(monkeypatch, answer=bank[:2])
    interview = start(candidate, world["app_ines"]).json()

    response = candidate.post(
        f"{URL}/{interview['id']}/answers",
        json={"question_id": str(bank[1]), "answer": "Une réponse"},
    )

    assert response.status_code == 409


def test_the_candidate_can_abandon_the_interview(
    candidate: TestClient, world, bank, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_agent(monkeypatch, answer=bank[:2])
    interview = start(candidate, world["app_ines"]).json()

    abandoned = candidate.post(f"{URL}/{interview['id']}/abandon").json()

    assert abandoned["status"] == "abandoned"
    assert abandoned["question"] is None
    again = candidate.post(
        f"{URL}/{interview['id']}/answers",
        json={"question_id": interview["question"]["id"], "answer": "Trop tard"},
    )
    assert again.status_code == 409


# Authorization
def test_the_interview_requires_the_candidate_role(
    api: TestClient, login, world, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_agent(monkeypatch)

    assert start(api, world["app_ines"]).status_code == 401
    login(world["user_ines"], "interview_manager")
    assert start(api, world["app_ines"]).status_code == 403


def test_another_candidates_application_is_not_found(
    api: TestClient, login, world, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_agent(monkeypatch)
    login(world["user_mehdi"], "candidate")

    assert start(api, world["app_ines"]).status_code == 404


def test_an_unknown_interview_is_not_found(candidate: TestClient) -> None:
    assert candidate.get(f"{URL}/{UNKNOWN_ID}").status_code == 404
    assert candidate.post(f"{URL}/{UNKNOWN_ID}/abandon").status_code == 404
    answers = candidate.post(
        f"{URL}/{UNKNOWN_ID}/answers", json={"question_id": UNKNOWN_ID, "answer": "x"}
    )
    assert answers.status_code == 404


# The selection body and its parsing
def test_the_selection_request_asks_for_a_json_list_of_identifiers() -> None:
    bank = [
        SimpleNamespace(
            id=uuid.uuid4(), topic="SQL", difficulty="easy", text="Qu'est-ce qu'une clé ?"
        )
    ]

    request = service.build_selection_request(Settings(), bank, 3)

    assert request["format"] == service.SELECTION_SCHEMA
    assert request["options"]["temperature"] == 0
    assert "3" in request["messages"][0]["content"]
    assert str(bank[0].id) in request["messages"][1]["content"]


def test_parse_selection_keeps_only_known_identifiers_in_order() -> None:
    first, second, third = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    bank = [SimpleNamespace(id=first), SimpleNamespace(id=second), SimpleNamespace(id=third)]
    content = json.dumps({"question_ids": [str(third), "inconnu", str(first), str(third), 42]})

    assert service.parse_selection(content, bank, 5) == [third, first]
