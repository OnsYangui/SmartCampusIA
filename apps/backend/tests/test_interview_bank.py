"""SA-78 — Interview question bank and evaluation criteria, per programme."""

import uuid
from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

from app.api.security import Principal, get_principal
from app.main import app
from tests.factories import UNKNOWN_ID, insert

MANAGE = "/api/v1/manage"
QUESTION = {
    "text": "Expliquez la différence entre une liste et un tableau.",
    "reference_answer": "Un tableau a une taille fixe et un accès direct ; une liste s'adapte.",
    "difficulty": "easy",
    "topic": "Structures de données",
}


@pytest.fixture
def login(conn: Connection) -> Iterator[Callable[..., None]]:
    def as_user(role: str, institution: uuid.UUID | None = None) -> None:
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

    yield as_user
    app.dependency_overrides.pop(get_principal, None)


@pytest.fixture
def manager(login, api: TestClient, catalog) -> TestClient:
    """An academic manager of the IIT."""
    login("academic_manager", catalog["iit"])
    return api


def questions_url(program: uuid.UUID) -> str:
    return f"{MANAGE}/programs/{program}/questions"


def criteria_url(program: uuid.UUID) -> str:
    return f"{MANAGE}/programs/{program}/criteria"


def new_question(api: TestClient, program: uuid.UUID, **values) -> dict:
    response = api.post(questions_url(program), json=QUESTION | values)
    assert response.status_code == 201, response.text
    return response.json()


def new_criterion(api: TestClient, program: uuid.UUID, weight: float = 40, **values) -> dict:
    body = {"label": "Clarté de l'expression", "weight": weight} | values
    response = api.post(criteria_url(program), json=body)
    assert response.status_code == 201, response.text
    return response.json()


# Authorization
CALLS = [
    ("get", f"/programs/{UNKNOWN_ID}/questions"),
    ("post", f"/programs/{UNKNOWN_ID}/questions"),
    ("get", f"/questions/{UNKNOWN_ID}"),
    ("put", f"/questions/{UNKNOWN_ID}"),
    ("delete", f"/questions/{UNKNOWN_ID}"),
    ("post", f"/questions/{UNKNOWN_ID}/publish"),
    ("get", f"/programs/{UNKNOWN_ID}/criteria"),
    ("post", f"/programs/{UNKNOWN_ID}/criteria"),
    ("get", f"/criteria/{UNKNOWN_ID}"),
    ("put", f"/criteria/{UNKNOWN_ID}"),
    ("post", f"/criteria/{UNKNOWN_ID}/publish"),
]


@pytest.mark.parametrize(("method", "path"), CALLS)
def test_the_bank_requires_authentication(api: TestClient, method: str, path: str) -> None:
    assert api.request(method, MANAGE + path, json={}).status_code == 401


@pytest.mark.parametrize(("method", "path"), CALLS)
def test_candidates_never_reach_the_bank(login, api: TestClient, method: str, path: str) -> None:
    login("candidate")

    assert api.request(method, MANAGE + path, json={}).status_code == 403


def test_an_interview_manager_reads_the_bank_but_cannot_change_it(
    login, api: TestClient, catalog
) -> None:
    login("academic_manager", catalog["iit"])
    question = new_question(api, catalog["info"])
    criterion = new_criterion(api, catalog["info"])
    login("interview_manager", catalog["iit"])

    assert api.get(questions_url(catalog["info"])).json()["total"] == 1
    assert api.get(f"{MANAGE}/questions/{question['id']}").status_code == 200
    assert api.get(f"{MANAGE}/criteria/{criterion['id']}").status_code == 200
    assert api.post(questions_url(catalog["info"]), json=QUESTION).status_code == 403
    assert api.put(f"{MANAGE}/questions/{question['id']}", json=QUESTION).status_code == 403
    assert api.post(f"{MANAGE}/questions/{question['id']}/publish").status_code == 403
    assert (
        api.post(criteria_url(catalog["info"]), json={"label": "x", "weight": 10}).status_code
        == 403
    )


def test_a_manager_only_reaches_the_bank_of_their_institution(
    login, manager: TestClient, catalog
) -> None:
    login("admin")
    foreign = new_question(manager, catalog["gestion"])  # an ISB programme
    login("academic_manager", catalog["iit"])

    assert manager.get(questions_url(catalog["gestion"])).status_code == 404
    assert manager.post(questions_url(catalog["gestion"]), json=QUESTION).status_code == 404
    assert manager.get(f"{MANAGE}/questions/{foreign['id']}").status_code == 404
    assert (
        manager.post(criteria_url(catalog["gestion"]), json={"label": "x", "weight": 5}).status_code
        == 404
    )


# Questions
def test_a_question_starts_as_a_draft_with_its_reference_answer(
    manager: TestClient, catalog
) -> None:
    question = new_question(manager, catalog["info"])

    assert question["status"] == "draft"
    assert question["difficulty"] == "easy"
    assert question["topic"] == "Structures de données"
    assert question["reference_answer"] == QUESTION["reference_answer"]
    assert question["program_id"] == str(catalog["info"])
    assert manager.get(f"{MANAGE}/questions/{question['id']}").json() == question


def test_the_difficulty_defaults_to_medium(manager: TestClient, catalog) -> None:
    body = {"text": QUESTION["text"], "reference_answer": "Une réponse."}

    response = manager.post(questions_url(catalog["info"]), json=body)

    assert response.status_code == 201
    assert response.json()["difficulty"] == "medium"
    assert response.json()["topic"] is None


@pytest.mark.parametrize(
    "change",
    [
        {"text": "Court ?"},
        {"text": "x" * 1001},
        {"reference_answer": "   "},
        {"reference_answer": "x" * 4001},
        {"difficulty": "impossible"},
        {"topic": ""},
    ],
)
def test_an_invalid_question_is_rejected(manager: TestClient, catalog, change: dict) -> None:
    response = manager.post(questions_url(catalog["info"]), json=QUESTION | change)

    assert response.status_code == 422


def test_questions_are_filtered_and_paginated(manager: TestClient, catalog) -> None:
    new_question(manager, catalog["info"], text="Qu'est-ce qu'une clé primaire ?", topic="SQL")
    hard = new_question(
        manager,
        catalog["info"],
        text="Comment concevoir un index efficace ?",
        difficulty="hard",
        topic="SQL",
    )
    new_question(manager, catalog["info"])
    new_question(manager, catalog["prepa"], text="Question d'une autre formation ?")
    manager.post(f"{MANAGE}/questions/{hard['id']}/publish")
    url = questions_url(catalog["info"])

    assert manager.get(url).json()["total"] == 3
    assert manager.get(url, params={"difficulty": "hard"}).json()["items"][0]["id"] == hard["id"]
    assert manager.get(url, params={"status": "published"}).json()["total"] == 1
    assert manager.get(url, params={"topic": "SQL"}).json()["total"] == 2
    assert manager.get(url, params={"q": "index"}).json()["total"] == 1
    page = manager.get(url, params={"size": 2, "page": 2}).json()
    assert (page["total"], len(page["items"]), page["page"]) == (3, 1, 2)
    assert manager.get(url, params={"difficulty": "huge"}).status_code == 422


def test_a_question_goes_from_draft_to_published_to_archived(manager: TestClient, catalog) -> None:
    question = new_question(manager, catalog["info"])
    url = f"{MANAGE}/questions/{question['id']}"

    assert manager.post(f"{url}/publish").json()["status"] == "published"
    assert manager.post(f"{url}/publish").status_code == 409  # only a draft can be published
    archived = manager.post(f"{url}/archive").json()
    assert (archived["status"], archived["is_active"]) == ("archived", False)
    assert manager.post(f"{url}/archive").status_code == 409


def test_editing_a_question_sends_it_back_to_draft(manager: TestClient, catalog) -> None:
    question = new_question(manager, catalog["info"])
    url = f"{MANAGE}/questions/{question['id']}"
    manager.post(f"{url}/publish")

    edited = manager.put(url, json=QUESTION | {"difficulty": "hard"}).json()
    assert (edited["status"], edited["difficulty"]) == ("draft", "hard")

    manager.post(f"{url}/publish")
    manager.post(f"{url}/archive")
    reopened = manager.put(url, json=QUESTION).json()
    assert (reopened["status"], reopened["is_active"]) == ("draft", True)


def test_deleting_a_question_archives_it(manager: TestClient, catalog) -> None:
    question = new_question(manager, catalog["info"])
    url = f"{MANAGE}/questions/{question['id']}"

    assert manager.delete(url).status_code == 204
    assert manager.delete(url).status_code == 204  # archiving twice changes nothing
    assert manager.get(url).json()["status"] == "archived"


def test_an_unknown_question_is_not_found(manager: TestClient) -> None:
    assert manager.get(f"{MANAGE}/questions/{UNKNOWN_ID}").status_code == 404
    assert manager.put(f"{MANAGE}/questions/{UNKNOWN_ID}", json=QUESTION).status_code == 404


# Criteria
def test_a_criterion_belongs_to_the_programme_or_to_one_of_its_questions(
    manager: TestClient, catalog
) -> None:
    question = new_question(manager, catalog["info"])
    general = new_criterion(manager, catalog["info"], weight=30, description="Vocabulaire précis")
    specific = new_criterion(
        manager, catalog["info"], weight=60, label="Exactitude", question_id=question["id"]
    )

    assert general["question_id"] is None
    assert general["status"] == "draft"
    assert general["weight"] == "30.00"
    assert specific["question_id"] == question["id"]
    url = criteria_url(catalog["info"])
    assert manager.get(url).json()["total"] == 2
    assert [c["id"] for c in manager.get(url, params={"program_wide": True}).json()["items"]] == [
        general["id"]
    ]
    assert [
        c["id"] for c in manager.get(url, params={"question_id": question["id"]}).json()["items"]
    ] == [specific["id"]]


def test_a_criterion_cannot_target_the_question_of_another_programme(
    manager: TestClient, catalog
) -> None:
    other = new_question(manager, catalog["prepa"])

    response = manager.post(
        criteria_url(catalog["info"]),
        json={"label": "Exactitude", "weight": 20, "question_id": other["id"]},
    )

    assert response.status_code == 422
    assert response.json()["details"][0]["field"] == "question_id"
    unknown = manager.post(
        criteria_url(catalog["info"]),
        json={"label": "Exactitude", "weight": 20, "question_id": str(UNKNOWN_ID)},
    )
    assert unknown.status_code == 422


@pytest.mark.parametrize(
    "change",
    [{"weight": 0}, {"weight": -5}, {"weight": 101}, {"weight": 10.123}, {"label": " "}],
)
def test_an_invalid_criterion_is_rejected(manager: TestClient, catalog, change: dict) -> None:
    body = {"label": "Clarté", "weight": 20} | change

    assert manager.post(criteria_url(catalog["info"]), json=body).status_code == 422


def test_published_weights_of_a_scope_cannot_exceed_100(manager: TestClient, catalog) -> None:
    question = new_question(manager, catalog["info"])
    first = new_criterion(manager, catalog["info"], weight=60)
    second = new_criterion(manager, catalog["info"], weight=40, label="Structure")
    third = new_criterion(manager, catalog["info"], weight=10, label="Bonus")
    on_question = new_criterion(
        manager, catalog["info"], weight=100, label="Exactitude", question_id=question["id"]
    )

    assert manager.post(f"{MANAGE}/criteria/{first['id']}/publish").status_code == 200
    assert manager.post(f"{MANAGE}/criteria/{second['id']}/publish").status_code == 200
    refused = manager.post(f"{MANAGE}/criteria/{third['id']}/publish")
    assert refused.status_code == 409
    assert "100" in refused.json()["message"]
    # Another scope (a question) has its own 100 %.
    assert manager.post(f"{MANAGE}/criteria/{on_question['id']}/publish").status_code == 200
    # Archiving one frees its weight.
    manager.post(f"{MANAGE}/criteria/{second['id']}/archive")
    assert manager.post(f"{MANAGE}/criteria/{third['id']}/publish").status_code == 200


def test_editing_a_criterion_sends_it_back_to_draft(manager: TestClient, catalog) -> None:
    criterion = new_criterion(manager, catalog["info"], weight=50)
    url = f"{MANAGE}/criteria/{criterion['id']}"
    manager.post(f"{url}/publish")

    edited = manager.put(url, json={"label": "Clarté", "weight": 70}).json()

    assert (edited["status"], edited["weight"]) == ("draft", "70.00")


def test_deleting_a_criterion_archives_it(manager: TestClient, catalog) -> None:
    criterion = new_criterion(manager, catalog["info"])
    url = f"{MANAGE}/criteria/{criterion['id']}"

    assert manager.delete(url).status_code == 204
    assert manager.get(url).json()["status"] == "archived"
    assert manager.post(f"{url}/publish").status_code == 409


def test_an_unknown_criterion_is_not_found(manager: TestClient) -> None:
    assert manager.get(f"{MANAGE}/criteria/{UNKNOWN_ID}").status_code == 404
    body = {"label": "Clarté", "weight": 10}
    assert manager.put(f"{MANAGE}/criteria/{UNKNOWN_ID}", json=body).status_code == 404


# Database rules
def test_the_database_keeps_a_criterion_on_a_question_of_its_own_programme(
    conn: Connection, catalog
) -> None:
    question = insert(
        conn,
        "interview_questions",
        program_id=catalog["prepa"],
        text="Une question ?",
        reference_answer="Une réponse.",
    )
    savepoint = conn.begin_nested()
    with pytest.raises(DBAPIError, match="fk_evaluation_criteria_question_id"):
        conn.execute(
            text(
                "INSERT INTO evaluation_criteria (program_id, question_id, label, weight) "
                "VALUES (:program, :question, 'Clarté', 10)"
            ),
            {"program": catalog["info"], "question": question},
        )
    savepoint.rollback()


def test_the_backend_role_cannot_physically_delete_bank_entries(conn: Connection, catalog) -> None:
    question = insert(
        conn,
        "interview_questions",
        program_id=catalog["info"],
        text="Une question ?",
        reference_answer="Une réponse.",
    )
    savepoint = conn.begin_nested()
    with pytest.raises(DBAPIError, match="permission denied"):
        conn.execute(text("DELETE FROM interview_questions WHERE id = :id"), {"id": question})
    savepoint.rollback()
