"""SA-70 — Equivalence request: upload, extraction of the subjects, corrections, submission."""

import asyncio
import json
import uuid
from collections.abc import Callable, Iterator
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection

from app.api.security import Principal, get_principal
from app.core.config import get_settings
from app.main import app
from app.services import equivalence_extraction as extraction
from app.services.chat import LLMResponseError, LLMTimeoutError
from app.services.equivalence_extraction import (
    ExtractedCourse,
    extract_courses,
    fill_scale,
    parse_courses,
    pieces,
)
from app.services.text_extraction import PageText
from tests.factories import UNKNOWN_ID, insert
from tests.indexing_support import make_pdf

URL = "/api/v1/equivalences"
TRANSCRIPT = make_pdf([["Releve de notes - Licence informatique", "Bases de donnees 14/20"]])
SYLLABUS = make_pdf([["Descriptif - Bases de donnees", "Modele relationnel, SQL, 42 h"]])
TRANSCRIPT_ANSWER = {
    "courses": [
        {"name": "Bases de données", "semester": 3, "credits": 4, "grade": 14, "grade_scale": 20},
        {
            "name": "Programmation Python",
            "semester": 1,
            "credits": 3,
            "grade": 25,
            "grade_scale": 20,
        },
        {"name": "  ", "credits": 2},
    ]
}
SYLLABUS_ANSWER = {
    "courses": [
        {"name": "Bases de donnees", "hours": 42, "description": "Modèle relationnel, SQL"},
        {"name": "Réseaux", "hours": 30},
    ]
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
def storage(tmp_path: Path) -> Path:
    """Files go to a temporary folder (the override is removed by conftest)."""
    settings = get_settings().model_copy(update={"equivalences_dir": tmp_path})
    app.dependency_overrides[get_settings] = lambda: settings
    return tmp_path


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """A fake model that answers according to the kind of document; records the texts read."""
    texts: list[str] = []

    async def answer(_settings, kind: str, text: str) -> str:
        texts.append(text)
        return json.dumps(TRANSCRIPT_ANSWER if kind == "transcript" else SYLLABUS_ANSWER)

    monkeypatch.setattr(extraction, "ask_model", answer)
    return texts


@pytest.fixture
def candidate(login, api: TestClient, storage: Path, model: list[str]) -> TestClient:
    login()
    return api


def upload(api: TestClient, request_id: str, kind: str, pdf: bytes = TRANSCRIPT):
    return api.post(
        f"{URL}/{request_id}/files",
        files={"file": ("releve.pdf", pdf, "application/pdf")},
        data={"kind": kind},
    )


def by_name(body: dict) -> dict[str, dict]:
    return {course["name"]: course for course in body["courses"]}


# --- Extraction (no database) ---------------------------------------------------------------


def test_pages_are_grouped_up_to_the_limit() -> None:
    pages = [PageText(1, "a" * 600), PageText(2, "b" * 600), PageText(3, "c" * 600)]
    assert [(page, len(text)) for page, text in pieces(pages, 1300)] == [(1, 1201), (3, 600)]


def test_a_piece_holds_a_bounded_number_of_lines() -> None:
    pages = [PageText(1, "\n".join(f"S1 | Matière {n} | 2" for n in range(40)))]
    assert [text.count("\n") + 1 for _, text in pieces(pages, 5000, max_lines=15)] == [15, 15, 10]


def test_a_piece_starts_with_the_semester_of_its_subjects() -> None:
    lines = ["Semestre 3", *[f"Matière {n} 14/20" for n in range(5)], "Semestre 4"]
    pages = [PageText(1, "\n".join([*lines, *[f"Module {n} 12/20" for n in range(6)]]))]
    first, second = pieces(pages, 5000, max_lines=10)
    assert first[1].startswith("Semestre 3")
    assert second[1].startswith("[Semestre 4]\nModule 3")


def test_a_grade_without_scale_takes_the_scale_of_the_document() -> None:
    read = [
        ExtractedCourse("Analyse", 1, grade=Decimal("12"), grade_scale=Decimal("20")),
        ExtractedCourse("Algèbre", 1, grade=Decimal("15")),
        ExtractedCourse("Stage", 2, grade=Decimal("45")),
    ]
    fill_scale(read)
    assert [course.grade_scale for course in read] == [Decimal("20"), Decimal("20"), None]


def test_wrong_values_of_the_model_become_empty() -> None:
    content = json.dumps(
        {
            "courses": [
                {"name": " Analyse ", "credits": "3,5", "semester": 2.5, "hours": -4},
                {"name": "Algèbre", "grade": 15, "grade_scale": 20, "study_year": True},
                {"credits": 3},
                "texte",
            ]
        }
    )
    analyse, algebre = parse_courses(content, page=2)
    assert (analyse.name, str(analyse.credits), analyse.semester, analyse.hours) == (
        "Analyse",
        "3.50",
        None,
        None,
    )
    assert (algebre.grade, algebre.grade_scale, algebre.study_year, algebre.page) == (
        15,
        20,
        None,
        2,
    )


def test_an_unreadable_piece_is_skipped_and_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    async def answer(_settings, kind: str, text: str) -> str:
        calls.append(text)
        if len(calls) == 2:
            raise LLMResponseError("cut")
        return json.dumps({"courses": [{"name": f"Matière {len(calls)}", "description": "x"}]})

    monkeypatch.setattr(extraction, "ask_model", answer)
    path = tmp_path / "releve.pdf"
    path.write_bytes(make_pdf([["a" * 400] * 2, ["b" * 400] * 2, ["c" * 400] * 2]))
    settings = get_settings().model_copy(update={"equivalence_chunk_chars": 900})

    pages, found, unread = asyncio.run(extract_courses(settings, path, "transcript"))
    assert (pages, unread, len(calls)) == (3, [2], 3)
    assert [course.name for course in found] == ["Matière 1", "Matière 3"]
    assert found[0].description is None  # never taken from a transcript


# --- API ------------------------------------------------------------------------------------


def test_only_a_signed_in_candidate_has_a_request(api: TestClient, login) -> None:
    assert api.get(URL).status_code == 401
    login("admin")
    assert api.post(URL, json={}).status_code == 403


def test_a_candidate_uploads_a_transcript_and_gets_its_subjects(
    candidate: TestClient, catalog, storage: Path, model: list[str]
) -> None:
    created = candidate.post(
        URL, json={"target_program_id": str(catalog["genie"]), "origin_institution": "FSS"}
    )
    assert created.status_code == 201
    request = created.json()
    assert request["status"] == "draft"
    assert request["target_program"]["code"] == "IIT-ING-GL"
    assert request["missing_fields"] == ["transcript", "courses"]

    response = upload(candidate, request["id"], "transcript")
    assert response.status_code == 201
    body = response.json()
    (stored,) = body["files"]
    assert stored["extraction_status"] == "succeeded"
    assert stored["page_count"] == 1
    assert len(list(storage.rglob("*.pdf"))) == 1
    assert "Bases de donnees 14/20" in model[0]

    courses = by_name(body)
    assert set(courses) == {"Bases de données", "Programmation Python"}
    database = courses["Bases de données"]
    assert (database["credits"], database["grade"], database["origin"]) == (
        "4.00",
        "14.00",
        "extracted",
    )
    assert database["source_page"] == 1
    # A grade above its scale is not trusted: the candidate will enter it.
    assert courses["Programmation Python"]["grade"] is None
    assert body["missing_fields"] == []


def test_a_description_completes_the_subjects_of_the_transcript(candidate: TestClient) -> None:
    request = candidate.post(URL, json={}).json()
    upload(candidate, request["id"], "transcript")
    body = upload(candidate, request["id"], "syllabus", SYLLABUS).json()

    courses = by_name(body)
    assert set(courses) == {"Bases de données", "Programmation Python", "Réseaux"}
    database = courses["Bases de données"]
    assert (database["hours"], database["description"]) == ("42.0", "Modèle relationnel, SQL")
    assert database["extracted_values"]["hours"] == "42.0"


def test_the_candidate_corrects_adds_and_removes_subjects(candidate: TestClient) -> None:
    request = candidate.post(URL, json={}).json()
    body = upload(candidate, request["id"], "transcript").json()
    python = by_name(body)["Programmation Python"]

    corrected = candidate.patch(
        f"{URL}/{request['id']}/courses/{python['id']}",
        json={"grade": 16, "grade_scale": 20, "credits": 4},
    )
    assert corrected.status_code == 200
    assert (corrected.json()["grade"], corrected.json()["origin"]) == ("16.00", "corrected")
    assert corrected.json()["credits"] == "4.00"
    assert corrected.json()["extracted_values"]["credits"] == "3.00"  # what was read stays

    too_high = candidate.patch(f"{URL}/{request['id']}/courses/{python['id']}", json={"grade": 21})
    assert too_high.status_code == 422
    assert (
        candidate.patch(
            f"{URL}/{request['id']}/courses/{python['id']}", json={"name": None}
        ).status_code
        == 422
    )

    added = candidate.post(f"{URL}/{request['id']}/courses", json={"name": "Anglais", "credits": 2})
    assert added.status_code == 201
    assert added.json()["origin"] == "added"

    database = by_name(body)["Bases de données"]
    assert candidate.delete(f"{URL}/{request['id']}/courses/{database['id']}").status_code == 204
    names = set(by_name(candidate.get(f"{URL}/{request['id']}").json()))
    assert names == {"Programmation Python", "Anglais"}


def test_removing_a_file_keeps_the_corrected_subjects(candidate: TestClient, storage: Path) -> None:
    request = candidate.post(URL, json={}).json()
    body = upload(candidate, request["id"], "transcript").json()
    python = by_name(body)["Programmation Python"]
    candidate.patch(f"{URL}/{request['id']}/courses/{python['id']}", json={"grade": 12})

    file_id = body["files"][0]["id"]
    assert candidate.delete(f"{URL}/{request['id']}/files/{file_id}").status_code == 204
    after = candidate.get(f"{URL}/{request['id']}").json()
    assert after["files"] == []
    assert list(by_name(after)) == ["Programmation Python"]
    assert by_name(after)["Programmation Python"]["source_file_id"] is None
    assert list(storage.rglob("*.pdf")) == []


def test_a_failed_extraction_is_kept_on_the_file_and_can_be_run_again(
    candidate: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def unavailable(*_args) -> str:
        raise LLMTimeoutError

    request = candidate.post(URL, json={}).json()
    with monkeypatch.context() as patch:
        patch.setattr(extraction, "ask_model", unavailable)
        body = upload(candidate, request["id"], "transcript").json()
    (failed,) = body["files"]
    assert failed["extraction_status"] == "failed"
    assert "Relancez" in failed["extraction_error"]
    assert body["courses"] == []

    again = candidate.post(f"{URL}/{request['id']}/files/{failed['id']}/extract")
    assert again.status_code == 200
    assert again.json()["files"][0]["extraction_status"] == "succeeded"
    assert len(again.json()["courses"]) == 2


def test_files_that_are_not_readable_pdfs_are_refused_or_explained(candidate: TestClient) -> None:
    request = candidate.post(URL, json={}).json()
    refused = candidate.post(
        f"{URL}/{request['id']}/files",
        files={"file": ("notes.txt", b"pas un pdf", "text/plain")},
        data={"kind": "transcript"},
    )
    assert refused.status_code == 422
    assert upload(candidate, request["id"], "autre").status_code == 422

    scanned = upload(candidate, request["id"], "transcript", make_pdf([[""]])).json()
    assert scanned["files"][0]["extraction_status"] == "failed"
    assert "OCR" in scanned["files"][0]["extraction_error"]


def test_the_target_must_be_an_engineering_programme(candidate: TestClient, catalog) -> None:
    for program in ("info", "closed", UNKNOWN_ID):
        response = candidate.post(
            URL, json={"target_program_id": str(catalog.get(program, program))}
        )
        assert response.status_code == 422


def test_one_draft_at_a_time_and_a_submitted_request_is_locked(
    candidate: TestClient, catalog
) -> None:
    request = candidate.post(URL, json={}).json()
    assert candidate.post(URL, json={}).status_code == 409

    incomplete = candidate.post(f"{URL}/{request['id']}/submit")
    assert incomplete.status_code == 422
    assert {item["field"] for item in incomplete.json()["details"]} >= {
        "target_program_id",
        "transcript",
    }

    upload(candidate, request["id"], "transcript")
    candidate.patch(f"{URL}/{request['id']}", json={"target_program_id": str(catalog["genie"])})
    submitted = candidate.post(f"{URL}/{request['id']}/submit")
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "submitted"
    assert submitted.json()["submitted_at"] is not None

    assert candidate.patch(f"{URL}/{request['id']}", json={}).status_code == 409
    assert upload(candidate, request["id"], "syllabus").status_code == 409
    assert candidate.post(f"{URL}/{request['id']}/courses", json={"name": "X"}).status_code == 409
    assert candidate.post(URL, json={}).status_code == 201  # a new request can start


def test_a_candidate_never_sees_the_request_of_another(candidate: TestClient, login) -> None:
    request = candidate.post(URL, json={}).json()
    login()
    assert candidate.get(f"{URL}/{request['id']}").status_code == 404
    assert candidate.get(URL).json() == []
