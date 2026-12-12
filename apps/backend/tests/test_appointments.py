"""SA-90 — Interview appointment: free slots, booking, confirmation, conflicts."""

import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.api.security import Principal, get_principal
from app.main import app
from tests.factories import UNKNOWN_ID, insert

APPLICATIONS = "/api/v1/applications"
OVERVIEW = "/api/v1/appointments/overview"
BOOK = "/api/v1/appointments"
COMPLETE = {
    "first_name": "Nour",
    "last_name": "Exemple",
    "phone": "+216 20 000 000",
    "birth_date": "2007-05-14",
    "city": "Sfax",
    "bac_section": "Mathématiques",
    "bac_average": 14.25,
    "bac_year": 2026,
}


@pytest.fixture
def login(conn: Connection) -> Iterator[Callable[..., uuid.UUID]]:
    def as_user(role: str = "candidate") -> uuid.UUID:
        user = insert(
            conn, "users", email=f"{uuid.uuid4()}@example.com", password_hash="x", role=role
        )
        principal = Principal(user_id=user, role=role, institution_id=None)
        app.dependency_overrides[get_principal] = lambda: principal
        return user

    yield as_user
    app.dependency_overrides.pop(get_principal, None)


@pytest.fixture
def campaign(conn: Connection, catalog) -> uuid.UUID:
    return insert(
        conn,
        "admission_campaigns",
        institution_id=catalog["iit"],
        name="Admissions IIT 2026-2027",
        academic_year="2026-2027",
        starts_on="2026-06-01",
        ends_on="2037-06-30",
        status="open",
    )


def manager(conn: Connection, institution: uuid.UUID) -> uuid.UUID:
    return insert(
        conn,
        "users",
        email=f"{uuid.uuid4()}@example.com",
        password_hash="x",
        role="interview_manager",
        institution_id=institution,
    )


def slot(conn: Connection, owner: uuid.UUID, days: float = 3, **values) -> uuid.UUID:
    start = datetime.now(UTC) + timedelta(days=days)
    row = {
        "published_by": owner,
        "starts_at": start,
        "ends_at": start + timedelta(minutes=30),
        "location": "IIT, bureau 12",
        "is_published": True,
    }
    return insert(conn, "interview_slots", **row | values)


def candidate(
    api: TestClient, conn: Connection, login, catalog, status: str | None = "ORIENTATION_VALIDEE"
) -> uuid.UUID:
    """A new candidate account with a submitted application, moved to `status`."""
    user = login()
    created = api.post(APPLICATIONS, json=COMPLETE | {"program_id": str(catalog["info"])})
    assert created.status_code == 201, created.text
    application = created.json()["id"]
    sent = api.post(f"{APPLICATIONS}/{application}/submit", json={"consent": True})
    assert sent.status_code == 200, sent.text
    if status:
        conn.execute(
            text("UPDATE applications SET status = :status WHERE id = :id"),
            {"status": status, "id": application},
        )
    return user


def test_routes_require_a_candidate_account(api: TestClient, login) -> None:
    assert api.get(OVERVIEW).status_code == 401
    login("admin")
    assert api.get(OVERVIEW).status_code == 403
    assert api.post(BOOK, json={"slot_id": UNKNOWN_ID}).status_code == 403


def test_without_a_submitted_application_there_is_nothing_to_book(api: TestClient, login) -> None:
    login()
    api.post(APPLICATIONS, json={})  # a draft is not a submitted application

    body = api.get(OVERVIEW).json()

    assert body == {"state": "no_application", "appointment": None, "slots": []}
    assert api.post(BOOK, json={"slot_id": UNKNOWN_ID}).status_code == 409


def test_before_the_orientation_is_validated_no_slot_is_offered(
    api: TestClient, conn: Connection, login, catalog, campaign
) -> None:
    owner = manager(conn, catalog["iit"])
    free = slot(conn, owner)
    candidate(api, conn, login, catalog, status=None)  # PREINSCRIT

    body = api.get(OVERVIEW).json()

    assert body["state"] == "not_ready"
    assert body["slots"] == []
    assert api.post(BOOK, json={"slot_id": str(free)}).status_code == 409


def test_only_published_future_free_slots_of_the_institution_are_offered(
    api: TestClient, conn: Connection, login, catalog, campaign
) -> None:
    iit, isb = manager(conn, catalog["iit"]), manager(conn, catalog["isb"])
    later = slot(conn, iit, days=5)
    sooner = slot(conn, iit, days=2)
    slot(conn, iit, days=4, is_published=False)  # not published (RM-06)
    slot(conn, iit, days=-1)  # already past
    slot(conn, isb, days=3)  # another institution
    candidate(api, conn, login, catalog)

    body = api.get(OVERVIEW).json()

    assert body["state"] == "open"
    assert [item["id"] for item in body["slots"]] == [str(sooner), str(later)]
    assert body["slots"][0]["location"] == "IIT, bureau 12"


def test_booking_confirms_the_appointment_and_plans_the_interview(
    api: TestClient, conn: Connection, login, catalog, campaign
) -> None:
    free = slot(conn, manager(conn, catalog["iit"]))
    user = candidate(api, conn, login, catalog)

    response = api.post(BOOK, json={"slot_id": str(free)})

    assert response.status_code == 201, response.text
    booked = response.json()
    assert booked["status"] == "accepted"
    assert booked["slot"]["id"] == str(free)
    overview = api.get(OVERVIEW).json()
    assert overview["state"] == "booked"
    assert overview["appointment"]["id"] == booked["id"]
    assert overview["slots"] == []
    assert api.get(APPLICATIONS).json()[0]["status"] == "ENTRETIEN_PLANIFIE"
    trace = conn.execute(
        text(
            "SELECT from_state, to_state FROM state_transitions "
            "WHERE actor_user_id = :user AND to_state = 'ENTRETIEN_PLANIFIE'"
        ),
        {"user": user},
    ).one()
    assert tuple(trace) == ("ORIENTATION_VALIDEE", "ENTRETIEN_PLANIFIE")


def test_a_second_booking_is_refused(
    api: TestClient, conn: Connection, login, catalog, campaign
) -> None:
    owner = manager(conn, catalog["iit"])
    first, second = slot(conn, owner, days=2), slot(conn, owner, days=3)
    candidate(api, conn, login, catalog)
    assert api.post(BOOK, json={"slot_id": str(first)}).status_code == 201

    response = api.post(BOOK, json={"slot_id": str(second)})

    assert response.status_code == 409
    assert "déjà un rendez-vous" in response.json()["message"]


def test_a_slot_taken_by_someone_else_is_no_longer_free(
    api: TestClient, conn: Connection, login, catalog, campaign
) -> None:
    owner = manager(conn, catalog["iit"])
    contested, other = slot(conn, owner, days=2), slot(conn, owner, days=3)
    candidate(api, conn, login, catalog)
    assert api.post(BOOK, json={"slot_id": str(contested)}).status_code == 201

    candidate(api, conn, login, catalog)  # a second candidate
    offered = [item["id"] for item in api.get(OVERVIEW).json()["slots"]]
    refused = api.post(BOOK, json={"slot_id": str(contested)})

    assert offered == [str(other)]
    assert refused.status_code == 409
    assert refused.json()["message"] == "Ce créneau n'est plus disponible"
    assert api.post(BOOK, json={"slot_id": str(other)}).status_code == 201


@pytest.mark.parametrize("kind", ["unpublished", "past", "other_institution", "unknown"])
def test_a_slot_the_candidate_cannot_have_is_reported_as_unavailable(
    api: TestClient, conn: Connection, login, catalog, campaign, kind: str
) -> None:
    iit, isb = manager(conn, catalog["iit"]), manager(conn, catalog["isb"])
    slots = {
        "unpublished": lambda: slot(conn, iit, is_published=False),
        "past": lambda: slot(conn, iit, days=-1),
        "other_institution": lambda: slot(conn, isb),
        "unknown": lambda: UNKNOWN_ID,
    }
    wanted = slots[kind]()
    candidate(api, conn, login, catalog)

    response = api.post(BOOK, json={"slot_id": str(wanted)})

    assert response.status_code == 409
    assert response.json()["message"] == "Ce créneau n'est plus disponible"