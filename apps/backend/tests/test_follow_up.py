"""SA-97 — Follow-up board of the academic manager: applications, profiles, appointments."""

import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection

from app.api.security import Principal, get_principal
from app.main import app
from tests.factories import UNKNOWN_ID, insert

URL = "/api/v1/follow-up"
NOW = datetime.now(UTC)


@pytest.fixture
def login(conn: Connection) -> Iterator[Callable[..., uuid.UUID]]:
    def as_user(role: str, institution: uuid.UUID | None = None) -> uuid.UUID:
        user = insert(
            conn,
            "users",
            email=f"{uuid.uuid4()}@example.com",
            password_hash="x",
            role=role,
            institution_id=institution,
        )
        principal = Principal(user_id=user, role=role, institution_id=institution)
        app.dependency_overrides[get_principal] = lambda: principal
        return user

    yield as_user
    app.dependency_overrides.pop(get_principal, None)


@pytest.fixture
def campaigns(conn: Connection, catalog) -> dict[str, uuid.UUID]:
    return {
        code: insert(
            conn,
            "admission_campaigns",
            institution_id=catalog[code],
            name=f"Admissions {code.upper()} 2026-2027",
            academic_year="2026-2027",
            starts_on="2026-06-01",
            ends_on="2027-06-30",
            status="open",
        )
        for code in ("iit", "isb")
    }


@pytest.fixture
def board(conn: Connection, catalog, campaigns) -> dict[str, uuid.UUID]:
    """Two IIT applications (one with an interview), one IIT draft, one ISB application."""

    def candidate(first_name: str | None, **values) -> uuid.UUID:
        user = insert(conn, "users", email=f"{first_name or uuid.uuid4()}@example.com".lower(),
                      password_hash="x", role="candidate")  # fmt: skip
        return insert(conn, "candidates", user_id=user, session_id_hash=uuid.uuid4().hex * 2,
                      first_name=first_name, last_name="Exemple", **values)  # fmt: skip

    def application(candidate_id, program, status, campaign=None) -> uuid.UUID:
        if status == "BROUILLON":
            return insert(conn, "applications", candidate_id=candidate_id, program_id=program,
                          status=status)  # fmt: skip
        consent = insert(conn, "consents", candidate_id=candidate_id, text_version="v1",
                         accepted_at=NOW)  # fmt: skip
        return insert(conn, "applications", candidate_id=candidate_id, program_id=program,
                      campaign_id=campaign, consent_id=consent, status=status,
                      submitted_at=NOW)  # fmt: skip

    ids: dict[str, uuid.UUID] = {}
    ids["nour"] = candidate("Nour", phone="+216 20 000 001")
    ids["mehdi"] = candidate("Mehdi")
    ids["draft"] = candidate(None)
    ids["isb"] = candidate("Salma")
    iit = campaigns["iit"]
    ids["nour_app"] = application(ids["nour"], catalog["info"], "PREINSCRIT", iit)
    ids["mehdi_app"] = application(ids["mehdi"], catalog["prepa"], "ENTRETIEN_PLANIFIE", iit)
    ids["draft_app"] = application(ids["draft"], catalog["info"], "BROUILLON")
    ids["isb_app"] = application(ids["isb"], catalog["gestion"], "PREINSCRIT", campaigns["isb"])

    interviewer = insert(conn, "users", email="entretien@example.com", password_hash="x",
                         role="interview_manager", institution_id=catalog["iit"])  # fmt: skip
    slot = insert(conn, "interview_slots", published_by=interviewer, location="IIT — salle B12",
                  starts_at=NOW + timedelta(days=3), ends_at=NOW + timedelta(days=3, minutes=30),
                  is_published=True)  # fmt: skip
    ids["appointment"] = insert(conn, "appointments", slot_id=slot,
                                application_id=ids["mehdi_app"], status="accepted",
                                observations="Notes de l'intervieweur")  # fmt: skip
    insert(conn, "state_transitions", candidate_id=ids["mehdi"], to_state="EN_PROFILAGE",
           actor_type="agent", created_at=NOW - timedelta(days=2))  # fmt: skip
    insert(conn, "state_transitions", candidate_id=ids["mehdi"], application_id=ids["mehdi_app"],
           from_state="ORIENTATION_VALIDEE", to_state="ENTRETIEN_PLANIFIE", actor_type="human",
           actor_user_id=interviewer)  # fmt: skip

    # Profiles: one oriented towards the IIT (two recommendations), one towards the ISB.
    ids["visitor"] = insert(conn, "candidates", session_id_hash=uuid.uuid4().hex * 2,
                            status="ORIENTE")  # fmt: skip
    insert(conn, "profiles", candidate_id=ids["visitor"], bac_section="Mathématiques",
           bac_average=13.5)  # fmt: skip
    for program, score in ((catalog["prepa"], 70), (catalog["info"], 82)):
        insert(conn, "recommendations", candidate_id=ids["visitor"], program_id=program,
               score=score, justification="Profil scientifique.")  # fmt: skip
    other = insert(conn, "candidates", session_id_hash=uuid.uuid4().hex * 2, status="ORIENTE")
    insert(conn, "recommendations", candidate_id=other, program_id=catalog["gestion"], score=60,
           justification="Intérêt pour la gestion.")  # fmt: skip
    return ids


@pytest.fixture
def manager(login, api: TestClient, catalog) -> TestClient:
    login("academic_manager", catalog["iit"])
    return api


@pytest.mark.parametrize("role", ["candidate", "admin", "interview_manager"])
def test_reserved_to_academic_managers(api: TestClient, login, catalog, role: str) -> None:
    assert api.get(f"{URL}/applications").status_code == 401
    institution = catalog["iit"] if role == "interview_manager" else None
    login(role, institution)
    for path in ("summary", "applications", "profiles", "appointments"):
        assert api.get(f"{URL}/{path}").status_code == 403


def test_applications_of_the_institution_only(manager: TestClient, board) -> None:
    body = manager.get(f"{URL}/applications").json()

    ids = {item["id"] for item in body["items"]}
    assert body["total"] == 3
    assert ids == {str(board[key]) for key in ("nour_app", "mehdi_app", "draft_app")}
    draft = next(item for item in body["items"] if item["status"] == "BROUILLON")
    assert "first_name" in draft["missing_fields"]
    assert draft["appointment"] is None


def test_the_board_shows_the_appointment(manager: TestClient, board) -> None:
    body = manager.get(f"{URL}/applications", params={"status": "ENTRETIEN_PLANIFIE"}).json()

    (row,) = body["items"]
    assert row["appointment"]["status"] == "accepted"
    assert row["appointment"]["location"] == "IIT — salle B12"
    assert "observations" not in row["appointment"]


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"q": "nour"}, {"nour_app"}),
        ({"q": "+216 20"}, {"nour_app"}),
        ({"q": "mehdi@example"}, {"mehdi_app"}),
        ({"appointment": True}, {"mehdi_app"}),
        ({"appointment": False}, {"nour_app", "draft_app"}),
        ({"status": "BROUILLON"}, {"draft_app"}),
    ],
)
def test_filters_find_an_application(manager: TestClient, board, params, expected) -> None:
    body = manager.get(f"{URL}/applications", params=params).json()

    assert {item["id"] for item in body["items"]} == {str(board[key]) for key in expected}


def test_filter_by_program(manager: TestClient, board, catalog) -> None:
    body = manager.get(f"{URL}/applications", params={"program_id": str(catalog["prepa"])}).json()

    assert [item["id"] for item in body["items"]] == [str(board["mehdi_app"])]


def test_application_detail(manager: TestClient, board) -> None:
    response = manager.get(f"{URL}/applications/{board['mehdi_app']}")

    body = response.json()
    assert response.status_code == 200
    assert body["first_name"] == "Mehdi"
    assert body["campaign_name"] == "Admissions IIT 2026-2027"
    assert body["consent_version"] == "v1"
    assert [item["status"] for item in body["appointments"]] == ["accepted"]
    assert [(step["to_state"], step["actor"]) for step in body["history"]] == [
        ("ENTRETIEN_PLANIFIE", "interview_manager"),
        ("EN_PROFILAGE", "agent"),
    ]
    assert "Notes de l'intervieweur" not in response.text


def test_another_institutions_application_is_not_found(manager: TestClient, board) -> None:
    for application in (board["isb_app"], UNKNOWN_ID):
        assert manager.get(f"{URL}/applications/{application}").status_code == 404


def test_profiles_keep_the_best_recommendation(manager: TestClient, board, catalog) -> None:
    body = manager.get(f"{URL}/profiles").json()

    (profile,) = body["items"]
    assert profile["candidate_id"] == str(board["visitor"])
    assert profile["first_name"] is None
    assert profile["bac_section"] == "Mathématiques"
    assert profile["recommendation"]["program"]["code"] == "IIT-LIC-INFO"
    assert profile["application_status"] is None
    prepa = manager.get(f"{URL}/profiles", params={"program_id": str(catalog["prepa"])}).json()
    assert prepa["items"][0]["recommendation"]["program"]["code"] == "IIT-PREPA"
    assert manager.get(f"{URL}/profiles", params={"status": "ABANDONNE"}).json()["total"] == 0


def test_appointments_of_the_institution(manager: TestClient, board) -> None:
    upcoming = manager.get(f"{URL}/appointments", params={"period": "upcoming"}).json()
    past = manager.get(f"{URL}/appointments", params={"period": "past"}).json()

    (row,) = upcoming["items"]
    assert row["first_name"] == "Mehdi"
    assert row["application_status"] == "ENTRETIEN_PLANIFIE"
    assert "observations" not in row
    assert past["total"] == 0


def test_summary_counts(manager: TestClient, board) -> None:
    body = manager.get(f"{URL}/summary").json()

    assert body["submitted"] == 2
    assert body["drafts"] == 1
    assert body["by_status"]["ENTRETIEN_PLANIFIE"] == 1
    assert body["profiles"] == 1
    assert body["appointments"] == 1
    assert body["upcoming_interviews"] == 1
    assert body["next_interview_at"] is not None
