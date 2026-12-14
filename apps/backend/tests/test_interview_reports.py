"""SA-80 — Evaluation of the interview answers and skills report."""

import json
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.api.security import Principal, get_principal
from app.main import app
from app.services import interview_evaluation as service
from app.services.chat import LLMUnavailableError
from tests.factories import UNKNOWN_ID, insert

URL = "/api/v1/interview-reports"
NOW = datetime.now(UTC)
GOOD = "Un tableau a une taille fixe alors qu'une liste peut grandir."


@pytest.fixture
def login() -> Iterator[Callable[..., None]]:
    def as_user(user: uuid.UUID, role: str, institution: uuid.UUID | None = None) -> None:
        principal = Principal(user_id=user, role=role, institution_id=institution)
        app.dependency_overrides[get_principal] = lambda: principal

    yield as_user
    app.dependency_overrides.pop(get_principal, None)


def user(conn: Connection, role: str, institution: uuid.UUID | None = None) -> uuid.UUID:
    return insert(
        conn,
        "users",
        email=f"{uuid.uuid4()}@example.com",
        password_hash="x",
        role=role,
        institution_id=institution,
    )


@pytest.fixture
def world(conn: Connection, catalog) -> dict[str, uuid.UUID]:
    """Ines (IIT computer science) answered three questions; the bank has two criteria."""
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
    ids["user_ines"] = user(conn, "candidate")
    person = insert(
        conn,
        "candidates",
        user_id=ids["user_ines"],
        session_id_hash=uuid.uuid4().hex * 2,
        first_name="Ines",
        last_name="Exemple",
    )
    consent = insert(conn, "consents", candidate_id=person, text_version="v1", accepted_at=NOW)
    application = insert(
        conn,
        "applications",
        candidate_id=person,
        program_id=catalog["info"],
        campaign_id=campaign,
        consent_id=consent,
        status="ENTRETIEN_PLANIFIE",
        submitted_at=NOW,
    )
    questions = [
        insert(
            conn,
            "interview_questions",
            program_id=catalog["info"],
            topic=f"Thème {n}",
            text=f"Question {n} ?",
            reference_answer=f"Réponse de référence {n}.",
            status="published",
        )
        for n in (1, 2, 3)
    ]
    ids["questions"] = questions
    ids["c_program"] = insert(
        conn,
        "evaluation_criteria",
        program_id=catalog["info"],
        label="Clarté",
        weight=40,
        status="published",
    )
    ids["c_question"] = insert(
        conn,
        "evaluation_criteria",
        program_id=catalog["info"],
        question_id=questions[0],
        label="Exactitude",
        weight=60,
        status="published",
    )
    # A draft criterion is never used.
    insert(
        conn,
        "evaluation_criteria",
        program_id=catalog["info"],
        label="Brouillon",
        weight=10,
    )
    ids["interview"] = insert(
        conn,
        "interview_sessions",
        application_id=application,
        program_id=catalog["info"],
        status="completed",
        question_ids=questions,
        current_index=3,
        completed_at=NOW,
    )
    for position, (question, answer) in enumerate(
        zip(questions, [GOOD, GOOD + " Exemple : list.", "Aucune idée"], strict=True)
    ):
        insert(
            conn,
            "interview_answers",
            session_id=ids["interview"],
            question_id=question,
            position=position,
            question_text=f"Question {position + 1} ?",
            answer_text=answer,
        )
    ids["manager"] = user(conn, "interview_manager", catalog["iit"])
    return ids


@pytest.fixture
def staff(api: TestClient, login, world) -> TestClient:
    """The API as the interview manager of the IIT."""
    login(world["manager"], "interview_manager", world["iit"])
    return api


def fake_agent(
    monkeypatch: pytest.MonkeyPatch,
    *,
    notes: list[int] | None = None,
    raw: list[str] | None = None,
    error: Exception | None = None,
) -> list:
    """Replaces the model: every criterion gets the next note of `notes`, or `raw` is returned."""
    calls: list = []
    queue = list(notes or [])

    async def ask_model(settings, item) -> str:
        calls.append(item)
        if error is not None:
            raise error
        if raw is not None:
            return raw[len(calls) - 1]
        note = queue.pop(0)
        return json.dumps(
            {
                "criteres": [
                    {"id": c["id"], "note": note, "justification": "ok"} for c in item.criteria
                ],
                "point_fort": "bonne définition",
                "difficulte": "manque d'exemples",
                "fiable": True,
                "raison": "",
            }
        )

    monkeypatch.setattr(service, "ask_model", ask_model)
    return calls


# Evaluation and synthesis
def test_the_report_grades_each_answer_on_its_criteria(
    staff: TestClient, world, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = fake_agent(monkeypatch, notes=[8, 4])

    response = staff.post(f"{URL}/{world['interview']}")

    assert response.status_code == 201
    report = response.json()
    # The third answer (« Aucune idée ») is too short: the agent is not asked.
    assert len(calls) == 2
    # Question 1: its own criterion and the programme's; question 2: the programme's only.
    assert {c["label"] for c in calls[0].criteria} == {"Clarté", "Exactitude"}
    assert [c["label"] for c in calls[1].criteria] == ["Clarté"]
    assert calls[0].reference == "Réponse de référence 1."
    first, second, third = report["evaluations"]
    assert first["score"] == 80 and second["score"] == 40
    assert third["reliable"] is False and third["score"] is None
    assert third["reason"] == "Réponse trop courte pour être évaluée"
    assert report["overall_score"] == "60.00"
    assert report["level"] == "bon"
    assert report["unreliable_count"] == 1
    assert report["strengths"] == ["Thème 1 : bonne définition"]
    assert report["difficulties"] == ["Thème 2 : manque d'exemples"]
    assert "1 réponse(s) à revoir" in report["summary"]


def test_the_weights_of_the_criteria_count_in_the_score() -> None:
    item = service.Item(
        position=0,
        topic=None,
        question="Q ?",
        reference="R.",
        answer=GOOD,
        criteria=[
            {"id": "a", "label": "A", "weight": 75},
            {"id": "b", "label": "B", "weight": 25},
        ],
    )
    content = json.dumps(
        {
            "criteres": [
                {"id": "a", "note": 10, "justification": ""},
                {"id": "b", "note": 2, "justification": ""},
            ],
            "point_fort": "",
            "difficulte": "",
            "fiable": True,
            "raison": "",
        }
    )
    assert service.grade(item, content)["score"] == 80  # (100 × 75 + 20 × 25) / 100


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        ("pas du json", "Évaluation de l'agent illisible"),
        (
            json.dumps(
                {
                    "criteres": [],
                    "point_fort": "",
                    "difficulte": "",
                    "fiable": False,
                    "raison": "Réponse hors sujet",
                }
            ),
            "Réponse hors sujet",
        ),
        (
            json.dumps(
                {
                    "criteres": [{"id": "reference", "note": 14, "justification": ""}],
                    "point_fort": "",
                    "difficulte": "",
                    "fiable": True,
                    "raison": "",
                }
            ),
            "Critère « Conformité à la réponse de référence » non noté correctement",
        ),
        (
            json.dumps(
                {
                    "criteres": [],
                    "point_fort": "",
                    "difficulte": "",
                    "fiable": True,
                    "raison": "",
                }
            ),
            "Critère « Conformité à la réponse de référence » non noté correctement",
        ),
    ],
)
def test_an_answer_that_cannot_be_graded_reliably_is_flagged(content: str, reason: str) -> None:
    item = service.Item(0, None, "Q ?", "R.", GOOD, [service.DEFAULT_CRITERION])
    evaluation = service.grade(item, content)
    assert evaluation["reliable"] is False
    assert evaluation["score"] is None
    assert evaluation["reason"] == reason


def test_without_any_reliable_answer_the_level_is_undetermined() -> None:
    item = service.Item(0, None, "Q ?", "R.", "Aucune idée", [service.DEFAULT_CRITERION])
    synthesis = service.synthesize([service._unreliable(item, "Réponse trop courte")])
    assert synthesis["overall_score"] is None
    assert synthesis["level"] == "indetermine"
    assert synthesis["unreliable_count"] == 1


@pytest.mark.parametrize(
    ("score", "level"),
    [(0, "insuffisant"), (39.9, "insuffisant"), (40, "moyen"), (60, "bon"), (80, "excellent")],
)
def test_the_level_follows_the_overall_score(score: float, level: str) -> None:
    assert service.level_of(score) == level


# Generation, storage and reading
def test_the_report_is_stored_and_read_again_without_the_model(
    staff: TestClient, world, conn: Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = fake_agent(monkeypatch, notes=[8, 4])
    staff.post(f"{URL}/{world['interview']}")

    again = staff.post(f"{URL}/{world['interview']}")
    read = staff.get(f"{URL}/{world['interview']}")

    assert again.status_code == 200
    assert read.status_code == 200 and read.json()["level"] == "bon"
    assert len(calls) == 2  # the model was called by the first generation only
    stored = conn.execute(
        text("SELECT generated_by, model FROM interview_reports WHERE session_id = :s"),
        {"s": world["interview"]},
    ).one()
    assert stored.generated_by == world["manager"]


def test_regenerate_evaluates_the_answers_again(
    staff: TestClient, world, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_agent(monkeypatch, notes=[8, 4, 10, 10])
    staff.post(f"{URL}/{world['interview']}")

    response = staff.post(f"{URL}/{world['interview']}", params={"regenerate": "true"})

    assert response.status_code == 200
    assert response.json()["level"] == "excellent"


def test_a_model_that_does_not_answer_gives_503_and_stores_nothing(
    staff: TestClient, world, conn: Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_agent(monkeypatch, error=LLMUnavailableError())

    response = staff.post(f"{URL}/{world['interview']}")

    assert response.status_code == 503
    count = conn.execute(text("SELECT count(*) FROM interview_reports")).scalar_one()
    assert count == 0


def test_a_report_not_generated_yet_is_not_found(staff: TestClient, world) -> None:
    assert staff.get(f"{URL}/{world['interview']}").status_code == 404


def test_the_list_shows_the_interviews_waiting_for_their_report(
    staff: TestClient, world, monkeypatch: pytest.MonkeyPatch
) -> None:
    pending = staff.get(URL, params={"pending": "true"}).json()
    assert [row["interview_id"] for row in pending["items"]] == [str(world["interview"])]
    assert pending["items"][0]["report_level"] is None

    fake_agent(monkeypatch, notes=[8, 4])
    staff.post(f"{URL}/{world['interview']}")

    assert staff.get(URL, params={"pending": "true"}).json()["total"] == 0
    done = staff.get(URL).json()["items"][0]
    assert done["report_level"] == "bon" and done["unreliable_count"] == 1


# Access
def test_an_interview_in_progress_has_no_report(staff: TestClient, world, conn: Connection) -> None:
    conn.execute(
        text(
            "UPDATE interview_sessions SET status = 'in_progress', completed_at = NULL,"
            " current_index = 2 WHERE id = :s"
        ),
        {"s": world["interview"]},
    )
    assert staff.post(f"{URL}/{world['interview']}").status_code == 404


def test_another_institution_does_not_see_the_interview(
    api: TestClient, login, world, conn: Connection
) -> None:
    login(user(conn, "interview_manager", world["isb"]), "interview_manager", world["isb"])
    assert api.post(f"{URL}/{world['interview']}").status_code == 404
    assert api.get(URL).json()["total"] == 0


def test_the_candidate_cannot_read_the_report(api: TestClient, login, world) -> None:
    login(world["user_ines"], "candidate")
    assert api.get(f"{URL}/{world['interview']}").status_code == 403


def test_an_unknown_interview_is_not_found(staff: TestClient) -> None:
    assert staff.get(f"{URL}/{UNKNOWN_ID}").status_code == 404
