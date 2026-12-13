"""SA-72 — Report of the equivalence request and decision of the academic manager."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.api.routes.equivalences import get_comparison_embedder
from app.api.security import Principal, get_principal
from app.main import app
from tests import test_equivalence_comparison as sa71
from tests.factories import insert

URL = "/api/v1/equivalence-reports"
CANDIDATE_URL = "/api/v1/equivalences"

curriculum = sa71.curriculum  # the engineering programme of the IIT and its two tracks


def act_as(role: str, institution: uuid.UUID | None, user: uuid.UUID | None = None) -> uuid.UUID:
    principal = Principal(user_id=user or uuid.uuid4(), role=role, institution_id=institution)
    app.dependency_overrides[get_principal] = lambda: principal
    return principal.user_id


@pytest.fixture(autouse=True)
def embed() -> Iterator[sa71.FakeEmbedder]:
    fake = sa71.FakeEmbedder()
    app.dependency_overrides[get_comparison_embedder] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_comparison_embedder, None)
    app.dependency_overrides.pop(get_principal, None)


@pytest.fixture
def candidate(conn: Connection) -> uuid.UUID:
    return insert(
        conn, "users", email="amira.candidate@example.com", password_hash="x", role="candidate"
    )


@pytest.fixture
def analysed(conn: Connection, api: TestClient, curriculum, candidate) -> uuid.UUID:
    """A submitted request of the candidate, pre-analysed once (SA-71)."""
    request = sa71.new_request(conn, candidate, curriculum["genie"], "submitted")
    conn.execute(
        text(
            "UPDATE candidates SET first_name = 'Amira', last_name = 'Ben Salah' "
            "WHERE user_id = :user"
        ),
        {"user": candidate},
    )
    conn.execute(
        text("UPDATE equivalence_requests SET origin_institution = 'ISET Sousse' WHERE id = :id"),
        {"id": request},
    )
    act_as("candidate", None, candidate)
    assert api.post(f"{CANDIDATE_URL}/{request}/analysis").status_code == 201
    return request


@pytest.fixture
def manager(conn: Connection, api: TestClient, catalog) -> uuid.UUID:
    user = insert(
        conn,
        "users",
        email="responsable@iit.example",
        password_hash="x",
        role="academic_manager",
        institution_id=catalog["iit"],
    )
    return act_as("academic_manager", catalog["iit"], user)


def report_status(conn: Connection, request: uuid.UUID) -> str:
    return conn.execute(
        text("SELECT status FROM equivalence_reports WHERE request_id = :id"), {"id": request}
    ).scalar_one()


def test_the_pre_analysis_records_a_report_to_examine(
    api: TestClient, conn: Connection, analysed: uuid.UUID, candidate: uuid.UUID
) -> None:
    assert report_status(conn, analysed) == "to_review"
    body = api.get(f"{CANDIDATE_URL}/{analysed}").json()
    assert body["report"] == {"status": "to_review", "decided_at": None, "comment": None}

    # Run again: still one report, it presents the new analysis.
    second = api.post(f"{CANDIDATE_URL}/{analysed}/analysis").json()
    rows = conn.execute(
        text("SELECT analysis_id FROM equivalence_reports WHERE request_id = :id"),
        {"id": analysed},
    ).all()
    assert [str(row.analysis_id) for row in rows] == [second["id"]]


def test_a_draft_has_no_report(
    api: TestClient, conn: Connection, curriculum, candidate: uuid.UUID
) -> None:
    draft = sa71.new_request(conn, candidate, curriculum["genie"], "draft")
    act_as("candidate", None, candidate)
    assert api.get(f"{CANDIDATE_URL}/{draft}").json()["report"] is None


def test_the_manager_lists_the_reports_of_their_institution(
    api: TestClient, analysed: uuid.UUID, manager: uuid.UUID, catalog
) -> None:
    page = api.get(URL).json()
    assert page["total"] == 1
    row = page["items"][0]
    assert row["request_id"] == str(analysed)
    assert row["status"] == "to_review"
    assert row["candidate"]["email"] == "amira.candidate@example.com"
    assert row["program"]["code"] == "IIT-ING-GL"
    assert row["best_track"] == {"track_code": "GLID", "track_name": "Parcours GLID", "rate": 59.1}

    assert api.get(URL, params={"status": "to_review"}).json()["total"] == 1
    assert api.get(URL, params={"status": "validated"}).json()["total"] == 0
    assert api.get(URL, params={"q": "ben sal"}).json()["total"] == 1
    assert api.get(URL, params={"q": "sousse"}).json()["total"] == 1
    assert api.get(URL, params={"q": "personne"}).json()["total"] == 0
    assert api.get(URL, params={"program_id": str(catalog["info"])}).json()["total"] == 0

    # The manager of another institution sees nothing of it.
    act_as("academic_manager", catalog["isb"])
    assert api.get(URL).json()["total"] == 0
    assert api.get(f"{URL}/{analysed}").status_code == 404
    response = api.post(f"{URL}/{analysed}/decision", json={"status": "validated"})
    assert response.status_code == 404


def test_the_report_gathers_the_request_the_subjects_and_the_results(
    api: TestClient, analysed: uuid.UUID, manager: uuid.UUID
) -> None:
    body = api.get(f"{URL}/{analysed}").json()
    assert body["status"] == "to_review"
    assert body["candidate"]["last_name"] == "Ben Salah"
    assert body["origin_institution"] == "ISET Sousse"
    assert len(body["courses"]) == 4
    assert body["corrected_courses"] == 4  # all added by hand in this test
    tracks = {track["track_code"]: track for track in body["analysis"]["tracks"]}
    assert tracks["GLID"]["rate"] == 59.1
    assert tracks["SDIA"]["missing_subjects"] == ["Systèmes logiques", "Statistique inférentielle"]
    assert body["best_track"]["track_code"] == "GLID"
    assert body["decision"] is None


def test_a_refusal_needs_a_reason_and_is_final(
    api: TestClient, conn: Connection, analysed: uuid.UUID, manager: uuid.UUID, candidate
) -> None:
    decision = f"{URL}/{analysed}/decision"
    response = api.post(decision, json={"status": "refused"})
    assert response.status_code == 422
    assert report_status(conn, analysed) == "to_review"

    reason = "Les matières de réseaux ne sont pas couvertes."
    response = api.post(decision, json={"status": "refused", "comment": reason})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "refused"
    assert body["decision"]["decided_by"] == "responsable@iit.example"
    assert body["decision"]["comment"] == reason

    # Signed in the audit log.
    audit = conn.execute(
        text("SELECT action, actor_user_id, reason FROM audit_logs WHERE entity_id = :id"),
        {"id": analysed},
    ).one()
    assert (audit.action, audit.actor_user_id, audit.reason) == ("refused", manager, reason)

    # Final: no second decision, no new pre-analysis.
    assert api.post(decision, json={"status": "validated"}).status_code == 409
    act_as("candidate", None, candidate)
    assert api.post(f"{CANDIDATE_URL}/{analysed}/analysis").status_code == 409
    state = api.get(f"{CANDIDATE_URL}/{analysed}").json()["report"]
    assert (state["status"], state["comment"]) == ("refused", reason)


def test_the_manager_validates_with_an_optional_remark(
    api: TestClient, conn: Connection, analysed: uuid.UUID, manager: uuid.UUID
) -> None:
    response = api.post(f"{URL}/{analysed}/decision", json={"status": "validated"})
    assert response.status_code == 200
    assert response.json()["decision"]["status"] == "validated"
    assert report_status(conn, analysed) == "validated"
    assert api.get(URL, params={"status": "validated"}).json()["total"] == 1


def test_an_unknown_decision_is_rejected(
    api: TestClient, analysed: uuid.UUID, manager: uuid.UUID
) -> None:
    response = api.post(f"{URL}/{analysed}/decision", json={"status": "to_review"})
    assert response.status_code == 422


@pytest.mark.parametrize("role", ["candidate", "admin", "interview_manager"])
def test_reserved_to_academic_managers(
    api: TestClient, analysed: uuid.UUID, catalog, role: str
) -> None:
    act_as(role, None if role in ("candidate", "admin") else catalog["iit"])
    assert api.get(URL).status_code == 403
    assert api.get(f"{URL}/{analysed}").status_code == 403
    assert api.post(f"{URL}/{analysed}/decision", json={"status": "validated"}).status_code == 403
