"""SA-96 — Publication status and validity dates of programs, specialties and subjects."""

import uuid
from collections.abc import Iterator
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.api.security import Principal, get_principal
from app.main import app
from tests.factories import UNKNOWN_ID

MANAGE = "/api/v1/manage"
TODAY = date.today()


@pytest.fixture
def admin(api: TestClient) -> Iterator[TestClient]:
    principal = Principal(user_id=uuid.uuid4(), role="admin", institution_id=None)
    app.dependency_overrides[get_principal] = lambda: principal
    yield api
    app.dependency_overrides.pop(get_principal, None)


def program_payload(institution: uuid.UUID, **values) -> dict:
    return {
        "institution_id": str(institution),
        "code": "IIT-MS-IA",
        "name": "Mastère en intelligence artificielle",
        "type": "mastere",
        "duration_years": 2,
    } | values


@pytest.mark.parametrize(
    "path",
    [
        f"/programs/{UNKNOWN_ID}/publish",
        f"/programs/{UNKNOWN_ID}/archive",
        f"/specialties/{UNKNOWN_ID}/publish",
        f"/subjects/{UNKNOWN_ID}/archive",
    ],
)
def test_publication_requires_authentication(api: TestClient, path: str) -> None:
    assert api.post(MANAGE + path).status_code == 401


def test_program_goes_from_draft_to_published_to_archived(admin: TestClient, catalog) -> None:
    created = admin.post(f"{MANAGE}/programs", json=program_payload(catalog["iit"]))
    program = created.json()
    assert program["status"] == "draft"
    assert program["valid_from"] is None

    url = f"{MANAGE}/programs/{program['id']}"
    refused = admin.post(f"{url}/publish")
    assert refused.status_code == 409
    assert refused.json()["message"] == "Indiquez un début de validité avant de publier"

    start = TODAY.isoformat()
    admin.put(url, json=program_payload(catalog["iit"], valid_from=start))
    published = admin.post(f"{url}/publish")
    assert published.status_code == 200
    assert published.json()["status"] == "published"
    assert admin.post(f"{url}/publish").status_code == 409

    archived = admin.post(f"{url}/archive")
    assert archived.json()["status"] == "archived"
    assert archived.json()["is_active"] is False
    assert admin.post(f"{url}/archive").status_code == 409


def test_editing_an_archived_program_reopens_it_as_a_draft(admin: TestClient, catalog) -> None:
    program = admin.post(f"{MANAGE}/programs", json=program_payload(catalog["iit"])).json()
    url = f"{MANAGE}/programs/{program['id']}"
    assert admin.delete(url).status_code == 204
    assert admin.get(url).json()["status"] == "archived"

    reopened = admin.put(url, json=program_payload(catalog["iit"]))

    assert reopened.json()["status"] == "draft"
    assert reopened.json()["is_active"] is True


def test_a_published_program_keeps_a_start_of_validity(admin: TestClient, catalog) -> None:
    payload = program_payload(catalog["iit"], valid_from=TODAY.isoformat())
    program = admin.post(f"{MANAGE}/programs", json=payload).json()
    url = f"{MANAGE}/programs/{program['id']}"
    admin.post(f"{url}/publish")

    response = admin.put(url, json=program_payload(catalog["iit"]))

    assert response.status_code == 409


def test_an_ended_validity_cannot_be_published(admin: TestClient, catalog) -> None:
    past = {
        "valid_from": (TODAY - timedelta(days=30)).isoformat(),
        "valid_until": (TODAY - timedelta(days=1)).isoformat(),
    }
    program = admin.post(f"{MANAGE}/programs", json=program_payload(catalog["iit"], **past))

    response = admin.post(f"{MANAGE}/programs/{program.json()['id']}/publish")

    assert response.status_code == 409
    assert response.json()["message"] == "La période de validité est déjà terminée"


def test_validity_must_be_ordered(admin: TestClient, catalog) -> None:
    payload = program_payload(
        catalog["iit"],
        valid_from=TODAY.isoformat(),
        valid_until=(TODAY - timedelta(days=1)).isoformat(),
    )

    assert admin.post(f"{MANAGE}/programs", json=payload).status_code == 422


def test_specialties_and_subjects_are_published_and_archived(admin: TestClient, catalog) -> None:
    start = TODAY.isoformat()
    specialty = admin.post(
        f"{MANAGE}/programs/{catalog['genie']}/specialties",
        json={"code": "GLID", "name": "Génie logiciel", "valid_from": start},
    ).json()
    subject = admin.post(
        f"{MANAGE}/programs/{catalog['genie']}/subjects",
        json={"name": "Algorithmique", "study_year": 1, "valid_from": start},
    ).json()
    assert specialty["status"] == subject["status"] == "draft"

    for kind, entry in (("specialties", specialty), ("subjects", subject)):
        url = f"{MANAGE}/{kind}/{entry['id']}"
        assert admin.post(f"{url}/publish").json()["status"] == "published"
        assert admin.post(f"{url}/archive").json()["status"] == "archived"
