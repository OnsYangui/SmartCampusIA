# ruff: noqa: F811, E501
"""E3-B4a — Dossiers d'équivalence après le retrait du consentement.

Gardes : plus de décision du responsable, de pré-analyse, d'extraction, de dépôt de fichier ni de
modification du candidat une fois le consentement retiré, avec le même verrou (candidat en
FOR SHARE jusqu'au commit) que le rapport d'entretien. La lecture des rapports reste possible.
Effacé au retrait : le nom d'origine des fichiers déposés (RM-13 : « son nom […] supprimés »).
Conservé faute de règle décidée (ni SA-11, SA-13 ni SA-14 ne couvrent les équivalences) : tout le reste.
"""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import Connection, event, text

from app.api.routes.equivalences import get_comparison_embedder
from app.main import app
from app.services import consent_withdrawal
from app.services import equivalence_extraction as extraction
from tests import test_equivalence_comparison as sa71
from tests.factories import insert
from tests.test_equivalence_reports import (  # noqa: F401  (fixtures)
    CANDIDATE_URL,
    URL,
    act_as,
    analysed,
    candidate,
    curriculum,
    embed,
    manager,
)
from tests.test_equivalences import SYLLABUS, TRANSCRIPT, model, storage  # noqa: F401

GENERIC = "Le consentement du candidat est retiré"


def withdraw_consent(conn: Connection, user: uuid.UUID) -> uuid.UUID:
    """What the withdrawal service commits first: the dated consent of the candidate."""
    me = conn.execute(
        text("SELECT id FROM candidates WHERE user_id = :u"), {"u": user}
    ).scalar_one()
    now = datetime.now(UTC)
    insert(conn, "consents", candidate_id=me, text_version="v1", accepted_at=now - timedelta(days=1), withdrawn_at=now)  # fmt: skip
    return me


def count(conn: Connection, table: str) -> int:
    return conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()  # noqa: S608


def statements(conn: Connection) -> list[str]:
    seen: list[str] = []

    def record(_conn, _cursor, statement, *_args) -> None:
        seen.append(" ".join(statement.split()))

    event.listen(conn.engine, "before_cursor_execute", record)
    return seen


# --- staff decision ---------------------------------------------------------------------


def test_aucune_decision_apres_le_retrait(
    conn, api: TestClient, analysed, manager, candidate
) -> None:
    withdraw_consent(conn, candidate)
    audits = count(conn, "audit_logs")

    response = api.post(f"{URL}/{analysed}/decision", json={"status": "validated"})

    assert response.status_code == 409
    assert GENERIC in response.json()["message"]
    assert conn.execute(text("SELECT status FROM equivalence_reports WHERE request_id = :i"), {"i": analysed}).scalar_one() == "to_review"  # fmt: skip
    assert count(conn, "audit_logs") == audits


def test_la_decision_verrouille_le_candidat_avant_d_ecrire(
    conn, api: TestClient, analysed, manager
) -> None:
    seen = statements(conn)

    assert api.post(f"{URL}/{analysed}/decision", json={"status": "validated"}).status_code == 200

    lock = next(i for i, s in enumerate(seen) if "FROM candidates" in s and "FOR SHARE" in s)
    write = next(i for i, s in enumerate(seen) if s.startswith("UPDATE equivalence_reports"))
    assert lock < write


def test_la_lecture_reste_possible_apres_le_retrait(
    conn, api: TestClient, analysed, manager, candidate
) -> None:
    withdraw_consent(conn, candidate)

    assert api.get(f"{URL}/{analysed}").status_code == 200
    assert api.get(URL).status_code == 200


def test_un_autre_candidat_garde_ses_decisions(
    conn, api: TestClient, analysed, manager, candidate, curriculum
) -> None:
    other = insert(conn, "users", email="autre@example.com", password_hash="x", role="candidate")
    request = sa71.new_request(conn, other, curriculum["genie"], "submitted")
    act_as("candidate", None, other)
    assert api.post(f"{CANDIDATE_URL}/{request}/analysis").status_code == 201
    withdraw_consent(conn, candidate)
    act_as("academic_manager", manager_institution(conn, manager), manager)

    assert api.post(f"{URL}/{request}/decision", json={"status": "validated"}).status_code == 200
    assert api.post(f"{URL}/{analysed}/decision", json={"status": "validated"}).status_code == 409


def manager_institution(conn: Connection, user: uuid.UUID) -> uuid.UUID:
    return conn.execute(
        text("SELECT institution_id FROM users WHERE id = :u"), {"u": user}
    ).scalar_one()


# --- pre-analysis ---------------------------------------------------------------------------


def test_aucune_pre_analyse_apres_le_retrait(conn, api: TestClient, analysed, candidate) -> None:
    withdraw_consent(conn, candidate)
    before = (count(conn, "equivalence_analyses"), count(conn, "equivalence_matches"))

    act_as("candidate", None, candidate)
    response = api.post(f"{CANDIDATE_URL}/{analysed}/analysis")

    assert response.status_code == 409 and GENERIC in response.json()["message"]
    assert (count(conn, "equivalence_analyses"), count(conn, "equivalence_matches")) == before


def test_retrait_pendant_la_comparaison_rien_n_est_ecrit(
    conn, api: TestClient, analysed, candidate, embed
) -> None:
    """Withdrawal committed while the vectors are computed: the late check refuses."""
    before = count(conn, "equivalence_analyses")
    calls = embed.calls

    class Withdrawing(sa71.FakeEmbedder):
        def __call__(self, texts):
            withdraw_consent(conn, candidate)
            return super().__call__(texts)

    app.dependency_overrides[get_comparison_embedder] = lambda: Withdrawing()
    act_as("candidate", None, candidate)
    response = api.post(f"{CANDIDATE_URL}/{analysed}/analysis")
    del calls

    assert response.status_code == 409
    assert count(conn, "equivalence_analyses") == before


def test_la_pre_analyse_verrouille_le_candidat_avant_d_ecrire(
    conn, api: TestClient, analysed, candidate
) -> None:
    seen = statements(conn)
    act_as("candidate", None, candidate)

    assert api.post(f"{CANDIDATE_URL}/{analysed}/analysis").status_code == 201

    lock = next(i for i, s in enumerate(seen) if "FROM candidates" in s and "FOR SHARE" in s)
    write = next(i for i, s in enumerate(seen) if s.startswith("INSERT INTO equivalence_analyses"))
    assert lock < write


# --- candidate edits, upload, extraction -----------------------------------------------------


def draft(conn: Connection, user: uuid.UUID, curriculum) -> uuid.UUID:
    return sa71.new_request(conn, user, curriculum["genie"], "draft")


def test_aucune_modification_du_candidat_apres_le_retrait(
    conn, api: TestClient, candidate, storage, curriculum
) -> None:
    request = draft(conn, candidate, curriculum)
    act_as("candidate", None, candidate)
    course = conn.execute(text("SELECT id FROM equivalence_courses WHERE request_id = :r LIMIT 1"), {"r": request}).scalar_one()  # fmt: skip
    withdraw_consent(conn, candidate)
    courses, files = count(conn, "equivalence_courses"), count(conn, "equivalence_files")

    base = f"{CANDIDATE_URL}/{request}"
    answers = [
        api.patch(base, json={"origin_institution": "Nouvelle université"}),
        api.post(f"{base}/courses", json={"name": "Chimie"}),
        api.patch(f"{base}/courses/{course}", json={"name": "Physique"}),
        api.post(f"{base}/submit"),
        api.post(f"{base}/files", files={"file": ("releve.pdf", TRANSCRIPT, "application/pdf")}, data={"kind": "transcript"}),
    ]  # fmt: skip

    assert [a.status_code for a in answers] == [409] * 5
    assert all(GENERIC in a.json()["message"] for a in answers)
    assert (count(conn, "equivalence_courses"), count(conn, "equivalence_files")) == (
        courses,
        files,
    )
    assert list(storage.rglob("*.pdf")) == []  # nothing stored on disk either


def test_aucune_extraction_apres_le_retrait(
    conn, api: TestClient, candidate, storage, model, curriculum
) -> None:
    request = draft(conn, candidate, curriculum)
    act_as("candidate", None, candidate)
    stored = storage / "x.pdf"
    stored.write_bytes(TRANSCRIPT)
    item = insert(conn, "equivalence_files", request_id=request, kind="transcript", original_name="releve.pdf", storage_uri="x.pdf", content_hash="a" * 64, size_bytes=10)  # fmt: skip
    withdraw_consent(conn, candidate)
    courses = count(conn, "equivalence_courses")

    response = api.post(f"{CANDIDATE_URL}/{request}/files/{item}/extract")

    assert response.status_code == 409 and model == []  # the model is not even called
    assert count(conn, "equivalence_courses") == courses


def test_retrait_pendant_l_extraction_rien_n_est_ecrit(
    conn, api: TestClient, candidate, storage, curriculum, monkeypatch
) -> None:
    request = draft(conn, candidate, curriculum)
    act_as("candidate", None, candidate)
    (storage / "x.pdf").write_bytes(TRANSCRIPT)
    item = insert(conn, "equivalence_files", request_id=request, kind="transcript", original_name="releve.pdf", storage_uri="x.pdf", content_hash="a" * 64, size_bytes=10)  # fmt: skip
    courses = count(conn, "equivalence_courses")

    async def answer(_settings, kind, text_):
        withdraw_consent(conn, candidate)  # the withdrawal commits while the model works
        return '{"courses": [{"name": "Bases de données"}]}'

    monkeypatch.setattr(extraction, "ask_model", answer)
    response = api.post(f"{CANDIDATE_URL}/{request}/files/{item}/extract")

    assert response.status_code == 409
    assert count(conn, "equivalence_courses") == courses


def test_l_extraction_verrouille_le_candidat_avant_d_ecrire(
    conn, api: TestClient, candidate, storage, model, curriculum
) -> None:
    request = draft(conn, candidate, curriculum)
    act_as("candidate", None, candidate)
    (storage / "x.pdf").write_bytes(TRANSCRIPT)
    item = insert(conn, "equivalence_files", request_id=request, kind="transcript", original_name="releve.pdf", storage_uri="x.pdf", content_hash="a" * 64, size_bytes=10)  # fmt: skip
    seen = statements(conn)

    assert api.post(f"{CANDIDATE_URL}/{request}/files/{item}/extract").status_code == 200

    lock = max(i for i, s in enumerate(seen) if "FROM candidates" in s and "FOR SHARE" in s)
    write = next(i for i, s in enumerate(seen) if s.startswith("INSERT INTO equivalence_courses"))
    assert lock < write


# --- minimisation at withdrawal ----------------------------------------------------------------


def test_le_retrait_efface_le_nom_d_origine_des_fichiers_et_rien_d_autre(conn, curriculum) -> None:
    from sqlalchemy.orm import Session

    user = insert(conn, "users", email="wafa@example.com", password_hash="x", role="candidate")
    other = insert(conn, "users", email="autre@example.com", password_hash="x", role="candidate")
    ids = {}
    for key, owner in (("me", user), ("other", other)):
        request = sa71.new_request(conn, owner, curriculum["genie"], "submitted")
        ids[key] = (request, insert(conn, "equivalence_files", request_id=request, kind="transcript", original_name=f"releve_Wafa_{key}.pdf", storage_uri=f"x/{key}.pdf", content_hash="b" * 64, size_bytes=10, extraction_error="Texte illisible"))  # fmt: skip
    insert(conn, "equivalence_courses", request_id=ids["me"][0], position=9, name="Algèbre", description="cours")  # fmt: skip
    candidate_id = conn.execute(
        text("SELECT id FROM candidates WHERE user_id = :u"), {"u": user}
    ).scalar_one()
    kept = "SELECT kind, storage_uri, content_hash, size_bytes, extraction_error FROM equivalence_files WHERE id = :i"
    snapshot = conn.execute(text(kept), {"i": ids["me"][1]}).one()
    other_before = conn.execute(
        text("SELECT * FROM equivalence_files WHERE id = :i"), {"i": ids["other"][1]}
    ).one()
    requests_before = conn.execute(text("SELECT origin_institution, origin_program, status FROM equivalence_requests WHERE id = :i"), {"i": ids["me"][0]}).one()  # fmt: skip
    courses_before = conn.execute(text("SELECT name, description, grade FROM equivalence_courses WHERE request_id = :i ORDER BY position"), {"i": ids["me"][0]}).all()  # fmt: skip

    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
        candidate = session.get_one(consent_withdrawal.Candidate, candidate_id)
        consent_withdrawal._erase_personal_text(session, candidate, [])
        consent_withdrawal._erase_personal_text(session, candidate, [])  # idempotent
        session.commit()

    mine = conn.execute(
        text("SELECT original_name FROM equivalence_files WHERE id = :i"), {"i": ids["me"][1]}
    ).scalar_one()
    assert mine == consent_withdrawal.REDACTED_TEXT
    assert (
        conn.execute(text(kept), {"i": ids["me"][1]}).one() == snapshot
    )  # hash, path, size, error kept
    assert (
        conn.execute(
            text("SELECT * FROM equivalence_files WHERE id = :i"), {"i": ids["other"][1]}
        ).one()
        == other_before
    )
    assert conn.execute(text("SELECT origin_institution, origin_program, status FROM equivalence_requests WHERE id = :i"), {"i": ids["me"][0]}).one() == requests_before  # fmt: skip
    assert conn.execute(text("SELECT name, description, grade FROM equivalence_courses WHERE request_id = :i ORDER BY position"), {"i": ids["me"][0]}).all() == courses_before  # fmt: skip
