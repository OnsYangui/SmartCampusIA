"""SA-76 — The agent guides the pre-registration and the interview booking in the chat.

It collects the information one question at a time, shows a summary with a confirmation and
records nothing before the candidate confirms (POST /sessions/{id}/confirmations/{id}).
"""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.agents import enrollment
from app.schemas.chat import ChatTurn

SESSIONS = "/api/v1/sessions"
PASSWORD = "motdepasse-test-1"


@pytest.fixture
def chat(api: TestClient) -> Iterator[TestClient]:
    """No embedding model (the procedures never need one); room for a whole dialogue."""
    from app.api.routes.chat import get_query_embedder
    from app.core.config import get_settings
    from app.main import app

    settings = get_settings().model_copy(
        update={"rate_limit_chat_per_session": 100, "rate_limit_chat_per_ip": 100}
    )
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_query_embedder] = lambda: None
    yield api
    app.dependency_overrides.pop(get_query_embedder, None)


@pytest.fixture
def campaigns(conn: Connection, catalog) -> dict[str, uuid.UUID]:
    for code in ("iit", "isb"):
        conn.execute(
            text(
                "INSERT INTO admission_campaigns (institution_id, name, academic_year, starts_on,"
                " ends_on, status) VALUES (:i, 'Admissions', '2026-2027', '2026-06-01',"
                " '2027-06-30', 'open')"
            ),
            {"i": catalog[code]},
        )
    return catalog


def csrf(api: TestClient) -> dict[str, str]:
    return {"X-CSRF-Token": api.cookies.get("csrf_token")}


def signed_in(api: TestClient) -> str:
    """A visitor who created an account and linked the conversation (SA-84)."""
    session_id = api.post(SESSIONS).json()["id"]
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    api.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD})
    api.post(f"{SESSIONS}/{session_id}/link", json={"consent": True}, headers=csrf(api))
    return session_id


def say(api: TestClient, session_id: str, message: str) -> dict:
    response = api.post(
        "/api/v1/chat",
        json={"conversation_id": session_id, "message": message},
        headers=csrf(api) if api.cookies.get("csrf_token") else {},
    )
    assert response.status_code == 200, response.text
    return response.json()


def confirm(api: TestClient, session_id: str, confirmation: dict, accepted: bool = True):
    return api.post(
        f"{SESSIONS}/{session_id}/confirmations/{confirmation['id']}",
        json={
            "tool": confirmation["tool"],
            "arguments": confirmation["arguments"],
            "accepted": accepted,
        },
        headers=csrf(api),
    )


def statuses(conn: Connection) -> list[str]:
    return list(conn.scalars(text("SELECT status FROM applications ORDER BY created_at")))


ANSWERS = [
    ("Ons", "nom de famille"),
    ("Rekik", "téléphone"),
    ("+216 20 123 456", "date de naissance"),
    ("14/05/2007", "ville"),
    ("Sousse", "section du bac"),
    ("Mathématiques", "moyenne du bac"),
    ("14,25", "année"),
    ("2025", "formation"),
]


def fill(api: TestClient, session_id: str) -> dict:
    reply = say(api, session_id, "Je veux me préinscrire")
    assert reply["message"].endswith("Quel est ton prénom ?")
    for answer, next_question in ANSWERS:
        reply = say(api, session_id, answer)
        assert next_question in reply["message"].splitlines()[-1].lower(), reply["message"]
    return say(api, session_id, "IIT-LIC-INFO")


# ---------------------------------------------------------------- pre-registration


def test_a_visitor_is_asked_to_sign_in_first(chat: TestClient, campaigns) -> None:
    session_id = chat.post(SESSIONS).json()["id"]

    reply = say(chat, session_id, "Je veux me préinscrire")

    assert "compte candidat" in reply["message"] and "confirmation" not in reply


def test_the_agent_collects_then_summarises_without_recording(
    chat: TestClient, conn: Connection, campaigns
) -> None:
    session_id = signed_in(chat)

    reply = fill(chat, session_id)

    confirmation = reply["confirmation"]
    assert reply["message"].startswith(enrollment.SUMMARY)
    assert confirmation["tool"] == "submit_preregistration"
    assert {
        "label": "Formation",
        "value": "Licence en informatique (IIT-LIC-INFO)",
        "group": "Formation",
    } in confirmation["summary"]
    assert confirmation["subtitle"] == "Licence en informatique · IIT"
    assert reply["procedure"]["missing"] == [] and len(reply["procedure"]["done"]) == 9
    assert confirmation["arguments"]["bac_average"] == "14.25"
    assert statuses(conn) == []  # nothing recorded before the confirmation


def test_confirming_submits_the_pre_registration(
    chat: TestClient, conn: Connection, campaigns
) -> None:
    session_id = signed_in(chat)
    confirmation = fill(chat, session_id)["confirmation"]

    response = confirm(chat, session_id, confirmation)

    assert response.status_code == 200, response.text
    assert "C’est envoyé" in response.json()["message"]
    assert statuses(conn) == ["PREINSCRIT"]
    city = conn.scalar(text("SELECT city FROM candidates WHERE city IS NOT NULL"))
    assert city == "Sousse"
    # The confirmation is used once only.
    assert confirm(chat, session_id, confirmation).status_code == 409


def test_cancelling_records_nothing(chat: TestClient, conn: Connection, campaigns) -> None:
    session_id = signed_in(chat)
    confirmation = fill(chat, session_id)["confirmation"]

    response = confirm(chat, session_id, confirmation, accepted=False)

    assert response.json()["message"] == enrollment.CANCELLED
    assert statuses(conn) == []


def test_changed_arguments_are_refused(chat: TestClient, conn: Connection, campaigns) -> None:
    session_id = signed_in(chat)
    confirmation = fill(chat, session_id)["confirmation"]
    confirmation["arguments"]["city"] = "Tunis"

    assert confirm(chat, session_id, confirmation).status_code == 409
    assert statuses(conn) == []


def test_another_account_cannot_confirm(chat: TestClient, conn: Connection, campaigns) -> None:
    session_id = signed_in(chat)
    confirmation = fill(chat, session_id)["confirmation"]
    chat.cookies.clear()
    other = signed_in(chat)

    assert confirm(chat, session_id, confirmation).status_code == 404
    assert confirm(chat, other, confirmation).status_code == 403
    assert statuses(conn) == []


def test_a_value_can_be_corrected_and_a_wrong_one_is_asked_again(
    chat: TestClient, campaigns
) -> None:
    session_id = signed_in(chat)
    say(chat, session_id, "je voudrais faire ma préinscription")
    say(chat, session_id, "Ons")
    reply = say(chat, session_id, "Prénom : Onsa")
    assert "- Prénom : Onsa" in reply["message"]
    assert reply["message"].endswith("Quel est ton nom de famille ?")
    say(chat, session_id, "Rekik")

    reply = say(chat, session_id, "pas de téléphone")

    assert "Ce numéro de téléphone n’est pas valide." in reply["message"]
    assert "téléphone" in reply["message"].splitlines()[-1]


def test_an_ambiguous_programme_lists_the_choices(chat: TestClient, campaigns) -> None:
    session_id = signed_in(chat)
    say(chat, session_id, "Je veux me préinscrire")
    for answer, _ in ANSWERS:
        say(chat, session_id, answer)

    reply = say(chat, session_id, "licence")

    assert "Plusieurs formations correspondent" in reply["message"]
    assert "IIT-LIC-INFO" in reply["message"] and "confirmation" not in reply


def test_the_values_of_the_draft_are_reused(chat: TestClient, conn: Connection, campaigns) -> None:
    session_id = signed_in(chat)
    chat.post(
        "/api/v1/applications",
        json={"first_name": "Ons", "last_name": "Rekik", "city": "Sfax"},
        headers=csrf(chat),
    )

    reply = say(chat, session_id, "Je veux me préinscrire")

    assert "- Ville : Sfax" in reply["message"]
    assert reply["message"].endswith(enrollment.FIELDS["phone"][1])
    assert reply["procedure"] == {
        "kind": "preregistration",
        "done": ["Prénom", "Nom", "Ville"],
        "missing": [
            "Téléphone",
            "Date de naissance",
            "Section du bac",
            "Moyenne du bac",
            "Année du bac",
            "Formation",
        ],
        "slots": [],
    }


def test_cancel_in_the_middle(chat: TestClient, campaigns) -> None:
    session_id = signed_in(chat)
    say(chat, session_id, "Je veux me préinscrire")

    assert say(chat, session_id, "annuler")["message"] == enrollment.CANCELLED


def test_a_question_leaves_the_procedure() -> None:
    history = [ChatTurn(role="assistant", content=f"{enrollment.NOTED}\n- Prénom : Ons\n\nQ ?")]

    assert enrollment.flow("Ons", history) == "preregistration"
    assert enrollment.flow("Quels sont les frais de l'IIT ?", history) is None
    assert enrollment.flow("Comment se passe l'entretien ?", []) is None
    assert enrollment.flow("Quels documents pour la préinscription à l'IIT ?", []) is None


# ---------------------------------------------------------------- interview


@pytest.fixture
def ready(chat: TestClient, conn: Connection, campaigns) -> str:
    """A signed-in candidate whose orientation is validated, and two free slots."""
    session_id = signed_in(chat)
    confirm(chat, session_id, fill(chat, session_id)["confirmation"])
    conn.execute(text("UPDATE applications SET status = 'ORIENTATION_VALIDEE'"))
    manager = conn.scalar(
        text(
            "INSERT INTO users (email, password_hash, role, institution_id) VALUES "
            "('rdv@example.com', 'x', 'interview_manager', :i) RETURNING id"
        ),
        {"i": campaigns["iit"]},
    )
    start = (datetime.now(UTC) + timedelta(days=2)).replace(hour=8, minute=0, second=0)
    for hours in (0, 1):
        conn.execute(
            text(
                "INSERT INTO interview_slots (published_by, starts_at, ends_at, location,"
                " is_published) VALUES (:m, :s, :e, 'Salle B12', true)"
            ),
            {
                "m": manager,
                "s": start + timedelta(hours=hours),
                "e": start + timedelta(hours=hours, minutes=30),
            },
        )
    return session_id


def test_the_candidate_chooses_a_slot_then_confirms(
    chat: TestClient, conn: Connection, ready: str
) -> None:
    reply = say(chat, ready, "Je veux réserver un rendez-vous")
    assert reply["message"].startswith(enrollment.SLOTS)
    assert "1. " in reply["message"] and "2. " in reply["message"]
    slots = reply["procedure"]["slots"]
    assert [slot["number"] for slot in slots] == [1, 2]
    assert slots[0]["location"] == "Salle B12" and slots[1]["start"].endswith(":00")

    reply = say(chat, ready, "le 2")
    confirmation = reply["confirmation"]
    assert reply["message"].startswith(enrollment.BOOKING)
    assert confirmation["tool"] == "book_interview"
    assert confirmation["slot"] == slots[1]
    assert conn.scalar(text("SELECT count(*) FROM appointments")) == 0

    response = confirm(chat, ready, confirmation)

    assert response.status_code == 200, response.text
    assert "C’est réservé" in response.json()["message"]
    assert statuses(conn) == ["ENTRETIEN_PLANIFIE"]
    reply = say(chat, ready, "Je veux réserver un rendez-vous")
    assert "déjà un rendez-vous" in reply["message"]


def test_no_slot_before_the_orientation_is_validated(chat: TestClient, campaigns) -> None:
    session_id = signed_in(chat)
    confirm(chat, session_id, fill(chat, session_id)["confirmation"])

    reply = say(chat, session_id, "je veux prendre un rendez-vous pour l'entretien")

    assert "orientation validée" in reply["message"] and "confirmation" not in reply


def test_a_slot_taken_meanwhile_is_not_offered(
    chat: TestClient, conn: Connection, ready: str
) -> None:
    say(chat, ready, "Je veux réserver un rendez-vous")
    first = conn.scalar(text("SELECT id FROM interview_slots ORDER BY starts_at LIMIT 1"))
    conn.execute(
        text("UPDATE interview_slots SET is_published = false WHERE id = :i"), {"i": first}
    )

    reply = say(chat, ready, "1")

    assert "vient d’être pris" in reply["message"] and "confirmation" not in reply


@pytest.mark.parametrize(
    "answer",
    ["Mathématiques", "J'ai un bac Mathématiques.", "bac Mathématiques", "Section : Mathématiques"],
)
def test_the_bac_section_keeps_only_its_name(answer: str) -> None:
    # The profiling quick reply sends « J'ai un bac … » (SA-87).
    assert enrollment._parse(None, "bac_section", answer) == ("Mathématiques", None)  # type: ignore[arg-type]
