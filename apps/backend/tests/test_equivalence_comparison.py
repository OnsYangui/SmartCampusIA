"""SA-71 — Comparison of the candidate's subjects with the engineering curriculum."""

import math
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.api.routes.equivalences import get_comparison_embedder
from app.api.security import Principal, get_principal
from app.main import app
from app.models import EquivalenceCourse, Subject
from app.services.embeddings import EmbeddingUnavailableError
from app.services.equivalence_comparison import (
    Thresholds,
    match_track,
    meaningful_words,
    same_name,
    similarities,
    summarize,
)
from tests.factories import insert

URL = "/api/v1/equivalences"
THRESHOLDS = Thresholds(strong=0.80, partial=0.65)


def axis(index: int, size: int = 8) -> list[float]:
    return [1.0 if n == index else 0.0 for n in range(size)]


def mix(a: int, b: int, weight: float) -> list[float]:
    """A vector whose cosine with axis(a) is `weight`."""
    rest = math.sqrt(1 - weight**2)
    return [x * weight + y * rest for x, y in zip(axis(a), axis(b), strict=True)]


# Official subjects on their own axis; the candidate's subjects at a chosen cosine.
VECTORS = {
    "Bases de données": axis(0),
    "Programmation Python": axis(1),
    "Systèmes logiques": axis(2),
    "Machine learning": axis(3),
    "Statistique inférentielle": axis(4),
    "Databases": mix(0, 7, 0.75),  # alone: partial...
    "Databases. Modèle relationnel, SQL": mix(0, 7, 0.92),  # ...its description makes it full
    "Machine learning appliqué": mix(3, 7, 0.70),  # partial (shares "machine", "learning")
    "Réseaux informatiques": mix(2, 7, 0.75),  # close vectors, but no word in common
    "Histoire de l'art": axis(6),
}


class FakeEmbedder:
    model = "fake-bge-m3"

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def __call__(self, texts):
        self.calls.append(list(texts))
        return [VECTORS.get(text, axis(5)) for text in texts]


class DownEmbedder(FakeEmbedder):
    def __call__(self, texts):
        raise EmbeddingUnavailableError("down")


@pytest.fixture
def embed() -> Iterator[FakeEmbedder]:
    fake = FakeEmbedder()
    app.dependency_overrides[get_comparison_embedder] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_comparison_embedder, None)


@pytest.fixture
def login(conn: Connection) -> Iterator[Callable[[], uuid.UUID]]:
    def as_candidate() -> uuid.UUID:
        user = insert(
            conn, "users", email=f"{uuid.uuid4()}@example.com", password_hash="x", role="candidate"
        )
        principal = Principal(user_id=user, role="candidate", institution_id=None)
        app.dependency_overrides[get_principal] = lambda: principal
        return user

    yield as_candidate
    app.dependency_overrides.pop(get_principal, None)


@pytest.fixture
def curriculum(conn: Connection, catalog) -> dict[str, uuid.UUID]:
    """Two tracks of the engineering programme: common core + one subject each."""
    genie = catalog["genie"]
    ids = {"genie": genie}
    for code in ("GLID", "SDIA"):
        ids[code] = insert(
            conn, "program_specialties", program_id=genie, code=code, name=f"Parcours {code}"
        )
    for name, year, credits, track in (
        ("Bases de données", 1, 3, None),
        ("Programmation Python", 1, 3, None),
        ("Systèmes logiques", 1, 2, None),
        ("Machine learning", 2, 3, "GLID"),
        ("Statistique inférentielle", 2, 2, "SDIA"),
    ):
        ids[name] = insert(
            conn,
            "subjects",
            program_id=genie,
            specialty_id=ids[track] if track else None,
            name=name,
            study_year=year,
            semester=2 * year - 1,
            credits=credits,
        )
    # Not offered today: never compared.
    insert(
        conn,
        "subjects",
        program_id=genie,
        name="Ancienne matière",
        study_year=1,
        credits=4,
        is_active=False,
    )
    return ids


def new_request(conn: Connection, user: uuid.UUID, program: uuid.UUID, status: str) -> uuid.UUID:
    candidate = insert(conn, "candidates", user_id=user, session_id_hash=uuid.uuid4().hex * 2)
    request = insert(
        conn,
        "equivalence_requests",
        candidate_id=candidate,
        target_program_id=program,
        status=status,
        submitted_at=None if status == "draft" else datetime.now(UTC),
    )
    for position, (name, credits, description) in enumerate(
        (
            ("Databases", 4, "Modèle relationnel, SQL"),
            ("programmation  PYTHON", 2, None),  # same name: similarity 1
            ("Machine learning appliqué", None, None),
            ("Histoire de l'art", 3, None),
        )
    ):
        insert(
            conn,
            "equivalence_courses",
            request_id=request,
            position=position,
            name=name,
            credits=credits,
            description=description,
            origin="added",
        )
    return request


@pytest.fixture
def submitted(conn: Connection, api: TestClient, login, curriculum) -> uuid.UUID:
    return new_request(conn, login(), curriculum["genie"], "submitted")


def tracks_of(body: dict) -> dict[str, dict]:
    return {track["track_code"]: track for track in body["tracks"]}


# --- Matching (no database) -----------------------------------------------------------------


def subject(name: str, credits: float | None = 3) -> Subject:
    return Subject(id=uuid.uuid4(), name=name, study_year=1, credits=credits)


def course(name: str, credits: float | None = None) -> EquivalenceCourse:
    return EquivalenceCourse(id=uuid.uuid4(), name=name, credits=credits)


def test_a_candidate_subject_covers_one_official_subject_the_closest_first() -> None:
    algebra, analysis = subject("Algèbre"), subject("Analyse")
    maths = course("Mathématiques", credits=6)
    scores = {(maths.id, algebra.id): 0.82, (maths.id, analysis.id): 0.90}
    first, second = match_track([algebra, analysis], [maths], scores, THRESHOLDS)
    assert (first.verdict, first.course) == ("missing", None)
    assert (second.verdict, second.course, second.coverage) == ("equivalent", maths, 1)


def test_fewer_credits_or_closer_contents_give_a_partial_cover() -> None:
    officials = [subject("Réseaux", 4), subject("Web", 2), subject("Stage", 2)]
    studied = [course("Réseaux", 2), course("Web"), course("Stage", 0)]
    scores = {(c.id, s.id): 0.0 for c in studied for s in officials}
    scores |= {
        (studied[0].id, officials[0].id): 0.95,
        (studied[1].id, officials[1].id): 0.70,
        (studied[2].id, officials[2].id): 0.99,
    }
    matches = match_track(officials, studied, scores, THRESHOLDS)
    assert [(m.verdict, m.coverage, m.credits_ratio) for m in matches] == [
        ("partial", Decimal("0.500"), Decimal("0.50")),  # half the credits
        ("partial", Decimal("0.500"), None),  # contents close, credits unknown
        ("missing", Decimal("0"), None),  # 0 credits: nothing acquired
    ]
    assert summarize(None, matches) | {"total": 8.0} == {
        "track_id": None,
        "track_code": None,
        "track_name": None,
        "rate": 37.5,  # (4 x 0.5 + 2 x 0.5) / 8
        "basis": "credits",
        "total": 8.0,
        "covered": 3.0,
        "by_year": [{"study_year": 1, "rate": 37.5}],
        "equivalent": 0,
        "partial": 2,
        "missing": 1,
    }


def test_without_credits_the_rate_counts_the_subjects() -> None:
    officials = [subject("A", None), subject("B", 3)]
    studied = [course("A")]
    scores = {(studied[0].id, officials[0].id): 1.0, (studied[0].id, officials[1].id): 0.0}
    summary = summarize(None, match_track(officials, studied, scores, THRESHOLDS))
    assert (summary["basis"], summary["rate"]) == ("subjects", 50.0)


def test_names_are_compared_without_plurals_and_need_a_word_in_common() -> None:
    assert same_name("Systèmes d'exploitation", "Système d'Exploitation")
    assert not same_name("Programmation Web 1", "Programmation Web 2")
    assert meaningful_words("Préparation à la certification DELF II") == {"certif", "delf"}

    logic = subject("Systèmes logiques")
    networks, db = course("Réseaux informatiques"), course("Databases")
    db.description = "Modèle relationnel, SQL"
    scores = similarities([logic, subject("Bases de données")], [networks, db], FakeEmbedder())
    assert scores[(networks.id, logic.id)] == 0  # 0.75 for bge-m3, yet not the same subject
    assert max(scores.values()) == pytest.approx(0.92)  # other words, but very close: kept


def test_a_transcript_in_english_is_compared_with_the_english_names() -> None:
    system = subject("Système d'Exploitation")
    logic = subject("Systèmes logiques")
    logic.name_en = "Digital Logic Systems"
    candidate = course("Operating System")
    vectors = {  # cosines measured with bge-m3
        "Système d'Exploitation": axis(0),
        "Operating Systems": axis(3),
        "Operating System": mix(0, 7, 0.57),
        "Systèmes logiques": axis(1),
        "Digital Logic Systems": axis(2),
    }

    def embed(texts):
        return [vectors[text] for text in texts]

    alone = similarities([system], [candidate], embed)[(candidate.id, system.id)]
    assert alone < THRESHOLDS.partial  # French name only: the subject would be missing
    system.name_en = "Operating Systems"
    scores = similarities([system, logic], [candidate], embed)
    assert scores[(candidate.id, system.id)] == 1  # same English name, singular or plural
    assert scores[(candidate.id, logic.id)] < THRESHOLDS.partial  # "system" alone is not enough


# --- API ------------------------------------------------------------------------------------


def test_the_subjects_are_compared_track_by_track(
    api: TestClient, submitted: uuid.UUID, embed: FakeEmbedder, conn: Connection
) -> None:
    response = api.post(f"{URL}/{submitted}/analysis")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["embedding_model"] == "fake-bge-m3"
    assert body["thresholds"] == {"strong": "0.80", "partial": "0.65"}
    assert set(body["criteria"]) == {"contents", "credits", "hours", "skills"}
    glid, sdia = tracks_of(body)["GLID"], tracks_of(body)["SDIA"]

    verdicts = {row["name"]: (row["verdict"], row["coverage"]) for row in glid["subjects"]}
    assert verdicts == {
        "Bases de données": ("equivalent", "1.000"),  # its description makes it close
        "Programmation Python": ("partial", "0.667"),  # 2 credits out of 3
        "Systèmes logiques": ("missing", "0.000"),
        "Machine learning": ("partial", "0.500"),  # contents partly close
    }
    assert (glid["rate"], glid["basis"], glid["total"]) == (59.1, "credits", 11.0)
    assert glid["by_year"] == [{"study_year": 1, "rate": 62.5}, {"study_year": 2, "rate": 50.0}]
    assert glid["missing_subjects"] == ["Systèmes logiques"]
    assert [c["name"] for c in glid["unused_courses"]] == ["Histoire de l'art"]
    python = next(row for row in glid["subjects"] if row["name"] == "Programmation Python")
    assert python["course"]["name"] == "programmation  PYTHON"
    assert (python["similarity"], python["credits_ratio"]) == ("1.000", "0.67")

    assert sdia["rate"] == 50.0  # (3 + 2.001) / 10
    assert sdia["missing_subjects"] == ["Systèmes logiques", "Statistique inférentielle"]
    assert {c["name"] for c in sdia["unused_courses"]} == {
        "Machine learning appliqué",
        "Histoire de l'art",
    }
    # Each distinct text is embedded once, the subject archived is never compared.
    texts = embed.calls[0]
    assert len(texts) == len(set(texts))
    assert "Ancienne matière" not in texts

    # Stored: the request is analysed, the result is read again as it was.
    status = conn.execute(
        text("SELECT status FROM equivalence_requests WHERE id = :id"), {"id": submitted}
    ).scalar_one()
    assert status == "analyzed"
    assert api.get(f"{URL}/{submitted}").json()["status"] == "analyzed"
    assert api.get(f"{URL}/{submitted}/analysis").json() == body
    stored = conn.execute(
        text("SELECT count(*) FROM equivalence_matches WHERE analysis_id = :id"),
        {"id": body["id"]},
    ).scalar_one()
    assert stored == 8  # 4 subjects per track

    # It can run again (a new analysis is kept next to the first one).
    assert api.post(f"{URL}/{submitted}/analysis").status_code == 201
    count = conn.execute(
        text("SELECT count(*) FROM equivalence_analyses WHERE request_id = :id"),
        {"id": submitted},
    ).scalar_one()
    assert count == 2


def test_a_draft_is_not_compared_and_nothing_is_shown_before(
    api: TestClient, conn: Connection, login, curriculum, embed: FakeEmbedder
) -> None:
    draft = new_request(conn, login(), curriculum["genie"], "draft")
    assert api.get(f"{URL}/{draft}/analysis").status_code == 404
    response = api.post(f"{URL}/{draft}/analysis")
    assert response.status_code == 409
    assert embed.calls == []


def test_a_programme_without_published_curriculum_cannot_be_compared(
    api: TestClient, conn: Connection, login, catalog, embed: FakeEmbedder
) -> None:
    request = new_request(conn, login(), catalog["genie"], "submitted")
    response = api.post(f"{URL}/{request}/analysis")
    assert response.status_code == 409
    assert "plan d'études" in response.json()["message"]


def test_the_request_of_another_candidate_is_not_found(
    api: TestClient, submitted: uuid.UUID, login, embed: FakeEmbedder
) -> None:
    login()  # someone else
    assert api.post(f"{URL}/{submitted}/analysis").status_code == 404
    assert api.get(f"{URL}/{submitted}/analysis").status_code == 404


def test_the_embedding_service_down_answers_503_and_changes_nothing(
    api: TestClient, submitted: uuid.UUID, conn: Connection
) -> None:
    app.dependency_overrides[get_comparison_embedder] = DownEmbedder
    try:
        response = api.post(f"{URL}/{submitted}/analysis")
    finally:
        app.dependency_overrides.pop(get_comparison_embedder, None)
    assert response.status_code == 503
    assert api.get(f"{URL}/{submitted}/analysis").status_code == 404


def test_staff_cannot_use_the_candidate_routes(api: TestClient, submitted: uuid.UUID) -> None:
    principal = Principal(user_id=uuid.uuid4(), role="admin", institution_id=None)
    app.dependency_overrides[get_principal] = lambda: principal
    assert api.get(f"{URL}/{submitted}/analysis").status_code == 403


def test_the_seed_records_the_official_plan_of_genie_informatique(conn: Connection) -> None:
    from sqlalchemy.orm import Session

    from app import seed
    from app.services.equivalence_comparison import curriculum

    seed.seed_reference(conn)
    seed.seed_reference(conn)  # idempotent
    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
        groups = curriculum(session, seed.uid("program", "IIT-ING-GL"))
    sizes = {track.code: len(subjects) for track, subjects in groups}
    assert sizes == {"ARSI": 63, "GLID": 63, "SDIA": 63}  # 33 common + 30 of the track
    credits = {track.code: sum(s.credits for s in subjects) for track, subjects in groups}
    assert set(credits.values()) == {Decimal(60 + 60 + 24)}  # S5: 30 ECTS - 6 of options
    assert all(s.name_en for _, subjects in groups for s in subjects)  # transcripts in English
