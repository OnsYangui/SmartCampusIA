"""SA-74 — Pre-registration: draft, required fields, submission."""

import uuid
from collections.abc import Callable, Iterator
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.api.security import Principal, get_principal
from app.main import app
from tests.factories import UNKNOWN_ID, insert

URL = "/api/v1/applications"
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
        starts_on=date.today() - timedelta(days=30),  # the window must contain today
        ends_on=date.today() + timedelta(days=300),
        status="open",
    )


@pytest.fixture
def candidate(login, api: TestClient) -> TestClient:
    login()
    return api


def draft(api: TestClient, **values) -> dict:
    response = api.post(URL, json=values)
    assert response.status_code == 201, response.text
    return response.json()


def test_routes_require_a_candidate_account(api: TestClient, login) -> None:
    assert api.get(URL).status_code == 401
    login("admin")
    assert api.post(URL, json={}).status_code == 403


def test_an_empty_draft_lists_every_required_field(candidate: TestClient) -> None:
    body = draft(candidate)

    assert body["status"] == "BROUILLON"
    assert body["submitted_at"] is None
    assert body["missing_fields"] == [*COMPLETE, "program_id"]


def test_the_draft_keeps_the_fields_already_saved(candidate: TestClient, catalog) -> None:
    created = draft(candidate, first_name="Nour", city="Sfax")

    response = candidate.patch(
        f"{URL}/{created['id']}", json={"bac_year": 2026, "program_id": str(catalog["info"])}
    )

    body = response.json()
    assert response.status_code == 200
    assert (body["first_name"], body["city"], body["bac_year"]) == ("Nour", "Sfax", 2026)
    assert body["program"]["code"] == "IIT-LIC-INFO"
    assert "first_name" not in body["missing_fields"]
    assert "program_id" not in body["missing_fields"]


def test_a_single_draft_per_candidate(candidate: TestClient) -> None:
    draft(candidate)

    assert candidate.post(URL, json={}).status_code == 409


@pytest.mark.parametrize(
    "values",
    [
        {"bac_average": 21},
        {"bac_year": 1980},
        {"phone": "abc"},
        {"birth_date": "2999-01-01"},
        {"first_name": "   "},
    ],
)
def test_invalid_values_are_refused(candidate: TestClient, values: dict) -> None:
    assert candidate.post(URL, json=values).status_code == 422


def test_only_offered_programs_can_be_chosen(candidate: TestClient, catalog, conn) -> None:
    unpublished = insert(
        conn, "programs", institution_id=catalog["iit"], code="IIT-NEW", name="Nouvelle",
        type="licence", duration_years=3, status="draft",
    )  # fmt: skip

    for program in (catalog["closed"], unpublished, UNKNOWN_ID):
        response = candidate.post(URL, json={"program_id": str(program)})
        assert response.status_code == 422
        assert response.json()["details"][0]["field"] == "program_id"


def test_an_incomplete_draft_cannot_be_submitted(candidate: TestClient, campaign) -> None:
    created = draft(candidate, first_name="Nour")

    response = candidate.post(f"{URL}/{created['id']}/submit", json={"consent": True})

    assert response.status_code == 422
    assert "last_name" in {detail["field"] for detail in response.json()["details"]}


def test_submission_needs_the_consent(candidate: TestClient, catalog, campaign) -> None:
    created = draft(candidate, **COMPLETE, program_id=str(catalog["info"]))

    response = candidate.post(f"{URL}/{created['id']}/submit", json={})

    assert response.status_code == 422
    assert response.json()["details"] == [
        {"field": "consent", "message": response.json()["details"][0]["message"]}
    ]


def test_submission_preregisters_the_candidate(
    candidate: TestClient, catalog, campaign, conn: Connection
) -> None:
    created = draft(candidate, **COMPLETE, program_id=str(catalog["info"]))

    response = candidate.post(f"{URL}/{created['id']}/submit", json={"consent": True})

    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "PREINSCRIT"
    assert body["campaign_id"] == str(campaign)
    assert body["submitted_at"] is not None
    assert body["missing_fields"] == []
    transition = conn.execute(
        text("SELECT from_state, to_state FROM state_transitions WHERE application_id = :id"),
        {"id": created["id"]},
    ).one()
    assert tuple(transition) == ("BROUILLON", "PREINSCRIT")
    # Once submitted, the application can no longer be changed nor submitted again.
    assert candidate.patch(f"{URL}/{created['id']}", json={"city": "Tunis"}).status_code == 409
    assert candidate.post(f"{URL}/{created['id']}/submit", json={}).status_code == 409
    # A new draft is allowed, but not a second application in the same campaign.
    second = draft(candidate, program_id=str(catalog["genie"]))
    response = candidate.post(f"{URL}/{second['id']}/submit", json={})
    assert response.status_code == 409


def test_submission_needs_an_open_campaign(candidate: TestClient, catalog) -> None:
    created = draft(candidate, **COMPLETE, program_id=str(catalog["gestion"]))

    response = candidate.post(f"{URL}/{created['id']}/submit", json={"consent": True})

    assert response.status_code == 409


def test_a_program_unpublished_after_the_draft_blocks_the_submission(
    candidate: TestClient, catalog, campaign, conn: Connection
) -> None:
    created = draft(candidate, **COMPLETE, program_id=str(catalog["info"]))
    conn.execute(
        text("UPDATE programs SET status = 'archived' WHERE id = :id"), {"id": catalog["info"]}
    )

    response = candidate.post(f"{URL}/{created['id']}/submit", json={"consent": True})

    assert response.status_code == 422


def test_another_candidates_application_is_not_found(api: TestClient, login) -> None:
    login()
    created = draft(api)
    login()

    assert api.get(f"{URL}/{created['id']}").status_code == 404
    assert api.patch(f"{URL}/{created['id']}", json={}).status_code == 404
    assert api.get(URL).json() == []


# --- Campaign validity: status open AND today inside [starts_on, ends_on] (both days included) ---
def _campaign_window(
    conn: Connection, institution: uuid.UUID, starts: int, ends: int, status: str = "open"
) -> uuid.UUID:
    """A campaign whose window starts `starts` days from today and ends `ends` days from today."""
    today = date.today()
    return insert(
        conn,
        "admission_campaigns",
        institution_id=institution,
        name="Admissions test",
        academic_year="2026-2027",
        starts_on=today + timedelta(days=starts),
        ends_on=today + timedelta(days=ends),
        status=status,
    )


@pytest.mark.parametrize(
    ("starts", "ends", "status", "accepted"),
    [
        (-10, 10, "open", True),
        (0, 10, "open", True),  # the first day is included
        (-10, 0, "open", True),  # the last day is included
        (-10, -1, "open", False),  # ended yesterday
        (1, 10, "open", False),  # starts tomorrow
        (-10, 10, "closed", False),
        (-10, 10, "draft", False),
    ],
)
def test_submission_needs_an_open_campaign_within_its_dates(
    candidate: TestClient, catalog, conn: Connection, starts, ends, status, accepted
) -> None:
    _campaign_window(conn, catalog["iit"], starts, ends, status)
    created = draft(candidate, **COMPLETE, program_id=str(catalog["info"]))

    response = candidate.post(f"{URL}/{created['id']}/submit", json={"consent": True})

    assert response.status_code == (200 if accepted else 409), response.text
    saved = candidate.get(f"{URL}/{created['id']}").json()
    if accepted:
        assert saved["status"] == "PREINSCRIT"
    else:  # the draft and its answers stay as they were
        assert saved["status"] == "BROUILLON" and saved["city"] == COMPLETE["city"]
        assert saved["campaign_id"] is None and saved["submitted_at"] is None


def test_the_campaign_check_has_one_definition(conn: Connection, catalog) -> None:
    from sqlalchemy.orm import Session

    from app.services.applications import open_campaign

    campaign = _campaign_window(conn, catalog["iit"], -5, 5)
    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
        today = date.today()
        assert open_campaign(session, catalog["iit"]).id == campaign
        assert open_campaign(session, catalog["iit"], today - timedelta(days=5)).id == campaign
        assert open_campaign(session, catalog["iit"], today + timedelta(days=5)).id == campaign
        assert open_campaign(session, catalog["iit"], today - timedelta(days=6)) is None
        assert open_campaign(session, catalog["iit"], today + timedelta(days=6)) is None
        assert open_campaign(session, catalog["isb"]) is None  # another institution's campaign
