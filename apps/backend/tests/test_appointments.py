"""SA-75 — Interview slots and appointments: record, consult, confirm, block a booked slot."""

import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.api.security import Principal, get_principal
from app.main import app
from tests.factories import UNKNOWN_ID, insert

NOW = datetime.now(UTC)
TOMORROW_9H = (NOW + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)


def at(hours: float) -> str:
    """A date `hours` after tomorrow 9:00, in the ISO format the API reads."""
    return (TOMORROW_9H + timedelta(hours=hours)).isoformat()


@pytest.fixture
def login() -> Iterator[Callable[..., None]]:
    def as_user(user: uuid.UUID, role: str, institution: uuid.UUID | None = None) -> None:
        principal = Principal(user_id=user, role=role, institution_id=institution)
        app.dependency_overrides[get_principal] = lambda: principal

    yield as_user
    app.dependency_overrides.pop(get_principal, None)


@pytest.fixture
def world(conn: Connection, catalog) -> dict[str, uuid.UUID]:
    """Interview managers of IIT and ISB; three candidates ready for an interview, one not yet."""
    ids = dict(catalog)

    def user(role: str, institution: uuid.UUID | None = None) -> uuid.UUID:
        return insert(
            conn,
            "users",
            email=f"{uuid.uuid4()}@example.com",
            password_hash="x",
            role=role,
            institution_id=institution,
        )

    for code in ("iit", "isb"):
        ids[f"manager_{code}"] = user("interview_manager", catalog[code])
        ids[f"campaign_{code}"] = insert(
            conn,
            "admission_campaigns",
            institution_id=catalog[code],
            name=f"Admissions {code}",
            academic_year="2026-2027",
            starts_on="2026-06-01",
            ends_on="2027-06-30",
            status="open",
        )

    def candidate(name: str, program: str, campaign: str, status="ORIENTATION_VALIDEE") -> None:
        ids[f"user_{name}"] = user("candidate")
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
            campaign_id=ids[campaign],
            consent_id=consent,
            status=status,
            submitted_at=NOW,
        )

    candidate("ines", "info", "campaign_iit")
    candidate("mehdi", "genie", "campaign_iit")
    candidate("salma", "gestion", "campaign_isb")
    candidate("nour", "info", "campaign_iit", status="PREINSCRIT")
    return ids


def slot(conn: Connection, manager: uuid.UUID, start: float, published: bool = True) -> uuid.UUID:
    return insert(
        conn,
        "interview_slots",
        published_by=manager,
        starts_at=at(start),
        ends_at=at(start + 0.5),
        location="Salle B12",
        is_published=published,
    )


@pytest.fixture
def manager(api: TestClient, login, world) -> TestClient:
    login(world["manager_iit"], "interview_manager", world["iit"])
    return api


def as_candidate(api: TestClient, login, world, name: str) -> TestClient:
    login(world[f"user_{name}"], "candidate")
    return api


def reserve(api: TestClient, application: uuid.UUID, slot_id: uuid.UUID):
    return api.post(
        "/api/v1/appointments", json={"application_id": str(application), "slot_id": str(slot_id)}
    )


# Roles
def test_routes_check_the_role(api: TestClient, login, world) -> None:
    assert api.get("/api/v1/slots").status_code == 401
    login(world["user_ines"], "candidate")
    assert api.post("/api/v1/slots", json={}).status_code == 403
    login(world["manager_iit"], "interview_manager", world["iit"])
    assert reserve(api, world["app_ines"], uuid.uuid4()).status_code == 403
    login(world["manager_iit"], "admin")
    assert api.get("/api/v1/slots").status_code == 403


# Recording slots
def test_the_manager_records_an_available_slot(manager: TestClient) -> None:
    response = manager.post(
        "/api/v1/slots", json={"starts_at": at(0), "ends_at": at(0.5), "location": "Salle B12"}
    )

    body = response.json()
    assert response.status_code == 201, response.text
    assert (body["location"], body["state"], body["appointment"]) == ("Salle B12", "free", None)


def test_a_slot_must_end_after_it_starts_and_be_in_the_future(manager: TestClient) -> None:
    backwards = manager.post("/api/v1/slots", json={"starts_at": at(1), "ends_at": at(0)})
    past = manager.post(
        "/api/v1/slots",
        json={"starts_at": (NOW - timedelta(hours=2)).isoformat(), "ends_at": NOW.isoformat()},
    )

    assert backwards.status_code == 422
    assert past.status_code == 422
    assert past.json()["details"][0]["field"] == "starts_at"


def test_two_slots_of_the_same_manager_cannot_overlap(manager: TestClient) -> None:
    assert manager.post("/api/v1/slots", json={"starts_at": at(0), "ends_at": at(1)}).is_success

    response = manager.post("/api/v1/slots", json={"starts_at": at(0.5), "ends_at": at(1.5)})

    assert response.status_code == 409


# Consulting slots
def test_the_manager_sees_the_slots_of_their_institution_only(
    manager: TestClient, conn: Connection, world
) -> None:
    mine = slot(conn, world["manager_iit"], 0)
    slot(conn, world["manager_isb"], 1)

    response = manager.get("/api/v1/slots")

    assert [row["id"] for row in response.json()] == [str(mine)]


def test_the_candidate_sees_free_future_published_slots_of_their_institution(
    api: TestClient, login, conn: Connection, world
) -> None:
    free = slot(conn, world["manager_iit"], 0)
    taken = slot(conn, world["manager_iit"], 1)
    slot(conn, world["manager_iit"], 2, published=False)
    slot(conn, world["manager_isb"], 3)
    insert(
        conn, "appointments", slot_id=taken, application_id=world["app_mehdi"], status="proposed"
    )

    candidate = as_candidate(api, login, world, "ines")
    response = candidate.get(
        "/api/v1/slots/available", params={"application_id": str(world["app_ines"])}
    )

    assert response.status_code == 200
    assert [row["id"] for row in response.json()] == [str(free)]


def test_slots_open_only_once_the_orientation_is_validated(api: TestClient, login, world) -> None:
    candidate = as_candidate(api, login, world, "nour")

    response = candidate.get(
        "/api/v1/slots/available", params={"application_id": str(world["app_nour"])}
    )

    assert response.status_code == 409


def test_another_candidates_application_is_not_found(api: TestClient, login, world) -> None:
    candidate = as_candidate(api, login, world, "ines")

    response = candidate.get(
        "/api/v1/slots/available", params={"application_id": str(world["app_mehdi"])}
    )

    assert response.status_code == 404


# Choosing a slot: confirmation and blocking
def test_choosing_a_slot_confirms_the_appointment(
    api: TestClient, login, conn: Connection, world
) -> None:
    slot_id = slot(conn, world["manager_iit"], 0)

    response = reserve(as_candidate(api, login, world, "ines"), world["app_ines"], slot_id)

    body = response.json()
    assert response.status_code == 201, response.text
    assert (body["status"], body["application_status"]) == ("accepted", "ENTRETIEN_PLANIFIE")
    assert body["slot"]["id"] == str(slot_id)
    transition = conn.execute(
        text("SELECT from_state, to_state FROM state_transitions WHERE application_id = :a"),
        {"a": world["app_ines"]},
    ).one()
    assert tuple(transition) == ("ORIENTATION_VALIDEE", "ENTRETIEN_PLANIFIE")


def test_a_booked_slot_is_blocked_for_the_other_candidates(
    api: TestClient, login, conn: Connection, world
) -> None:
    slot_id = slot(conn, world["manager_iit"], 0)

    first = reserve(as_candidate(api, login, world, "ines"), world["app_ines"], slot_id)
    mehdi = as_candidate(api, login, world, "mehdi")
    available = mehdi.get(
        "/api/v1/slots/available", params={"application_id": str(world["app_mehdi"])}
    )
    second = reserve(mehdi, world["app_mehdi"], slot_id)

    assert first.status_code == 201, first.text
    assert available.json() == []
    assert second.status_code == 409
    assert "déjà réservé" in second.json()["message"]


def test_the_manager_sees_who_booked_the_slot(
    api: TestClient, login, conn: Connection, world
) -> None:
    slot_id = slot(conn, world["manager_iit"], 0)
    reserve(as_candidate(api, login, world, "ines"), world["app_ines"], slot_id)
    login(world["manager_iit"], "interview_manager", world["iit"])

    row = api.get("/api/v1/slots", params={"state": "booked"}).json()[0]

    assert row["state"] == "booked"
    assert row["appointment"]["first_name"] == "Ines"
    assert row["appointment"]["program"]["code"] == "IIT-LIC-INFO"


def test_a_candidate_books_one_appointment_per_application(
    api: TestClient, login, conn: Connection, world
) -> None:
    candidate = as_candidate(api, login, world, "ines")
    assert reserve(candidate, world["app_ines"], slot(conn, world["manager_iit"], 0)).is_success

    response = reserve(candidate, world["app_ines"], slot(conn, world["manager_iit"], 1))

    assert response.status_code == 409  # the application is now ENTRETIEN_PLANIFIE


def test_unpublished_or_other_institution_slots_cannot_be_reserved(
    api: TestClient, login, conn: Connection, world
) -> None:
    candidate = as_candidate(api, login, world, "ines")

    hidden = reserve(candidate, world["app_ines"], slot(conn, world["manager_iit"], 0, False))
    elsewhere = reserve(candidate, world["app_ines"], slot(conn, world["manager_isb"], 1))
    unknown = reserve(candidate, world["app_ines"], uuid.UUID(UNKNOWN_ID))

    assert (hidden.status_code, elsewhere.status_code, unknown.status_code) == (404, 404, 404)


def test_no_reservation_before_the_orientation_is_validated(
    api: TestClient, login, conn: Connection, world
) -> None:
    candidate = as_candidate(api, login, world, "nour")

    response = reserve(candidate, world["app_nour"], slot(conn, world["manager_iit"], 0))

    assert response.status_code == 409
