"""E3-A — Le candidat se désiste : POST /applications/{id}/withdraw (SA-3 BF-08, RM-13).

Le dossier passe à ABANDONNE depuis un état non final (SA-3), tracé dans state_transitions
(RM-10). Le compte, le consentement et l'identité ne changent pas : ce n'est pas un retrait du
consentement (E3-B).
"""

import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.api.cookies import CSRF_COOKIE, CSRF_HEADER
from app.api.security import Principal, get_principal
from app.core.passwords import hash_password
from app.main import app
from tests.factories import insert

NOW = datetime.now(UTC)
WITHDRAWABLE = [
    "PREINSCRIT",
    "QCM_TERMINE",
    "ORIENTATION_VALIDEE",
    "ENTRETIEN_PLANIFIE",
    "ENTRETIEN_REALISE",
    "COMPLEMENT_DEMANDE",
    "ADMIS",
]
NOM = "Wafa"  # une valeur personnelle qui ne doit jamais apparaître dans une trace


@pytest.fixture
def campaign(conn: Connection, catalog) -> uuid.UUID:
    return insert(
        conn,
        "admission_campaigns",
        institution_id=catalog["iit"],
        name="Admissions test",
        academic_year="2026-2027",
        starts_on=date.today() - timedelta(days=30),
        ends_on=date.today() + timedelta(days=300),
        status="open",
    )


def person(conn, catalog, campaign, status="PREINSCRIT", role="candidate", password="x") -> dict:
    user = insert(
        conn,
        "users",
        email=f"{uuid.uuid4()}@example.com",
        password_hash=password,
        role=role,
    )
    candidate = insert(
        conn,
        "candidates",
        user_id=user,
        session_id_hash=uuid.uuid4().hex * 2,
        first_name=NOM,
        last_name="Exemple",
    )
    consent = insert(conn, "consents", candidate_id=candidate, text_version="v1", accepted_at=NOW)
    application = insert(
        conn,
        "applications",
        candidate_id=candidate,
        program_id=catalog["info"],
        campaign_id=campaign,
        consent_id=consent,
        status=status,
        submitted_at=NOW,
    )
    return {"user": user, "candidate": candidate, "application": application, "consent": consent}


@pytest.fixture
def login() -> Iterator[Callable[..., None]]:
    def as_user(user: uuid.UUID, role: str = "candidate") -> None:
        principal = Principal(user_id=user, role=role, institution_id=None)
        app.dependency_overrides[get_principal] = lambda: principal

    yield as_user
    app.dependency_overrides.pop(get_principal, None)


def url(application: uuid.UUID) -> str:
    return f"/api/v1/applications/{application}/withdraw"


def status_of(conn: Connection, application: uuid.UUID) -> str:
    return conn.execute(
        text("SELECT status FROM applications WHERE id = :i"), {"i": application}
    ).scalar_one()


def transitions(conn: Connection, application: uuid.UUID) -> list:
    return list(
        conn.execute(
            text(
                "SELECT from_state, to_state, actor_type, actor_user_id, reason "
                "FROM state_transitions WHERE application_id = :i ORDER BY created_at"
            ),
            {"i": application},
        )
    )


@pytest.mark.parametrize("state", WITHDRAWABLE)
def test_le_candidat_se_desiste_depuis_un_etat_non_final(
    api: TestClient, conn, catalog, campaign, login, state
) -> None:
    me = person(conn, catalog, campaign, state)
    login(me["user"])
    reponse = api.post(url(me["application"]), json={"confirm": True})
    assert reponse.status_code == 200, reponse.text
    assert reponse.json()["status"] == "ABANDONNE"
    assert status_of(conn, me["application"]) == "ABANDONNE"
    (transition,) = transitions(conn, me["application"])
    assert transition.from_state == state and transition.to_state == "ABANDONNE"
    assert (transition.actor_type, transition.actor_user_id) == ("human", me["user"])
    assert NOM not in (transition.reason or "")


@pytest.mark.parametrize("state", ["INSCRIT", "REFUSE", "BROUILLON"])
def test_un_etat_final_ou_un_brouillon_ne_se_retire_pas(
    api: TestClient, conn, catalog, campaign, login, state
) -> None:
    me = person(conn, catalog, campaign, state)
    login(me["user"])
    assert api.post(url(me["application"]), json={"confirm": True}).status_code == 409
    assert status_of(conn, me["application"]) == state
    assert transitions(conn, me["application"]) == []


def test_un_desistement_deja_fait_est_sans_effet(
    api: TestClient, conn, catalog, campaign, login
) -> None:
    me = person(conn, catalog, campaign, "PREINSCRIT")
    login(me["user"])
    premier = api.post(url(me["application"]), json={"confirm": True})
    second = api.post(url(me["application"]), json={"confirm": True})
    assert (premier.status_code, second.status_code) == (200, 200)
    assert second.json()["status"] == "ABANDONNE"
    assert len(transitions(conn, me["application"])) == 1


@pytest.mark.parametrize("corps", [{}, {"confirm": False}, {"confirm": "oui"}, {"confirme": True}])
def test_la_confirmation_explicite_est_exigee(
    api: TestClient, conn, catalog, campaign, login, corps
) -> None:
    me = person(conn, catalog, campaign)
    login(me["user"])
    assert api.post(url(me["application"]), json=corps).status_code == 422
    assert status_of(conn, me["application"]) == "PREINSCRIT"


def test_le_dossier_d_un_autre_candidat_reste_intact(
    api: TestClient, conn, catalog, campaign, login
) -> None:
    moi, autre = person(conn, catalog, campaign), person(conn, catalog, campaign)
    login(moi["user"])
    assert api.post(url(autre["application"]), json={"confirm": True}).status_code == 404
    assert status_of(conn, autre["application"]) == "PREINSCRIT"
    assert transitions(conn, autre["application"]) == []
    assert api.post(url(uuid.uuid4()), json={"confirm": True}).status_code == 404


def test_seul_un_compte_candidat_peut_se_desister(
    api: TestClient, conn, catalog, campaign, login
) -> None:
    me = person(conn, catalog, campaign)
    assert api.post(url(me["application"]), json={"confirm": True}).status_code == 401
    staff = person(conn, catalog, campaign, role="admin")
    login(staff["user"], "admin")
    assert api.post(url(me["application"]), json={"confirm": True}).status_code == 403
    assert status_of(conn, me["application"]) == "PREINSCRIT"


def test_le_compte_le_consentement_et_l_identite_sont_conserves(
    api: TestClient, conn, catalog, campaign, login
) -> None:
    me = person(conn, catalog, campaign)
    login(me["user"])
    api.post(url(me["application"]), json={"confirm": True})
    user = conn.execute(
        text("SELECT is_active FROM users WHERE id = :i"), {"i": me["user"]}
    ).scalar_one()
    consent = conn.execute(
        text("SELECT withdrawn_at FROM consents WHERE id = :i"), {"i": me["consent"]}
    ).scalar_one()
    nom = conn.execute(
        text("SELECT first_name FROM candidates WHERE id = :i"), {"i": me["candidate"]}
    ).scalar_one()
    assert (user, consent, nom) == (True, None, NOM)


def _rendez_vous(conn, application, heures: float, statut: str) -> uuid.UUID:
    manager = insert(
        conn, "users", email=f"{uuid.uuid4()}@example.com", password_hash="x", role="admin"
    )
    debut = NOW + timedelta(hours=heures)
    slot = insert(
        conn,
        "interview_slots",
        published_by=manager,
        starts_at=debut,
        ends_at=debut + timedelta(minutes=30),
        is_published=True,
    )
    return insert(conn, "appointments", slot_id=slot, application_id=application, status=statut)


def test_les_rendez_vous_a_venir_sont_annules_et_le_creneau_est_libere(
    api: TestClient, conn, catalog, campaign, login
) -> None:
    me = person(conn, catalog, campaign, "ENTRETIEN_PLANIFIE")
    futur = _rendez_vous(conn, me["application"], 48, "accepted")
    propose = _rendez_vous(conn, me["application"], 72, "proposed")
    passe = _rendez_vous(conn, me["application"], -48, "done")
    login(me["user"])
    corps = api.post(url(me["application"]), json={"confirm": True}).json()
    assert corps["appointments_cancelled"] == 2

    def statut(i):
        return conn.execute(
            text("SELECT status FROM appointments WHERE id = :i"), {"i": i}
        ).scalar_one()

    assert (statut(futur), statut(propose), statut(passe)) == ("cancelled", "cancelled", "done")
    libres = conn.execute(
        text(
            "SELECT count(*) FROM appointments WHERE application_id = :a "
            "AND status IN ('proposed','accepted')"
        ),
        {"a": me["application"]},
    ).scalar_one()
    assert libres == 0  # le créneau n'est plus bloqué


def test_la_trace_et_la_reponse_ne_contiennent_aucune_valeur_personnelle(
    api: TestClient, conn, catalog, campaign, login
) -> None:
    me = person(conn, catalog, campaign)
    login(me["user"])
    reponse = api.post(url(me["application"]), json={"confirm": True})
    assert NOM not in reponse.text
    assert set(reponse.json()) == {"id", "status", "appointments_cancelled"}
    audit = conn.execute(text("SELECT count(*) FROM audit_logs WHERE entity_id = :i"),
                         {"i": me["application"]}).scalar_one()  # fmt: skip
    assert audit == 0  # le journal des dossiers est state_transitions


def test_csrf_est_exige_avec_les_vrais_cookies(api: TestClient, conn, catalog, campaign) -> None:
    mot_de_passe = "Un-mot-de-passe-solide-42"
    me = person(conn, catalog, campaign, password=hash_password(mot_de_passe))
    email = conn.execute(
        text("SELECT email FROM users WHERE id = :i"), {"i": me["user"]}
    ).scalar_one()
    api.post("/api/v1/auth/login", json={"email": email, "password": mot_de_passe})
    assert api.post(url(me["application"]), json={"confirm": True}).status_code == 403
    assert status_of(conn, me["application"]) == "PREINSCRIT"
    ok = api.post(
        url(me["application"]),
        json={"confirm": True},
        headers={CSRF_HEADER: api.cookies[CSRF_COOKIE]},
    )
    assert ok.status_code == 200
    assert status_of(conn, me["application"]) == "ABANDONNE"
