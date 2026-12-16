"""E3-B — Retrait du consentement et anonymisation du candidat (SA-13, SA-11, RM-13).

SA-13 : le compte est anonymisé (e-mail remplacé, mot de passe invalidé, compte désactivé), le nom,
le téléphone et les conversations sont supprimés ; le dossier et ses transitions restent, sans
identité. L'endpoint est éteint par défaut (`consent_withdrawal_enabled`).
"""

# ruff: noqa: F811, E501
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text
from sqlalchemy.orm import Session

from app.api.cookies import CSRF_COOKIE, CSRF_HEADER
from app.api.security import Principal
from app.core.config import get_settings
from app.core.passwords import hash_password, verify_password
from app.main import app
from app.services import consent_withdrawal
from tests.factories import insert
from tests.test_withdrawal import campaign, person  # noqa: F401  (fixtures)

PASSWORD = "Un-mot-de-passe-solide-42"
URL = "/api/v1/me/consent/withdraw"
BODY = {"password": PASSWORD, "confirmation": "RETIRER"}
NAME = "Wafa"


@pytest.fixture
def enabled() -> Iterator[None]:
    reglages = get_settings().model_copy(update={"consent_withdrawal_enabled": True})
    app.dependency_overrides[get_settings] = lambda: reglages
    yield
    app.dependency_overrides.pop(get_settings, None)


@pytest.fixture
def session(conn: Connection) -> Iterator[Session]:
    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
        yield session


def member(conn, catalog, campaign, status="PREINSCRIT", **kw) -> dict:  # noqa: F811
    me = person(conn, catalog, campaign, status, password=hash_password(PASSWORD), **kw)
    me["email"] = conn.execute(
        text("SELECT email FROM users WHERE id = :i"), {"i": me["user"]}
    ).scalar_one()
    return me


def conversation(conn, me) -> uuid.UUID:
    conv = insert(conn, "conversations", candidate_id=me["candidate"])
    insert(conn, "messages", conversation_id=conv, sender="candidate", content=f"Je suis {NAME}")
    insert(conn, "agent_tool_calls", conversation_id=conv, tool="x", outcome="ok",
           arguments="{}", arguments_hash="h")  # fmt: skip
    insert(conn, "agent_confirmations", conversation_id=conv, tool="preinscrire",
           arguments='{"valeurs":{"city":"Sfax"}}', summary="{}",
           expires_at=datetime.now(UTC) + timedelta(minutes=5))  # fmt: skip
    return conv


def sign_in(api: TestClient, me) -> None:
    assert (
        api.post(
            "/api/v1/auth/login", json={"email": me["email"], "password": PASSWORD}
        ).status_code
        == 200
    )


def withdraw(api: TestClient, body=BODY, csrf: bool = True):
    headers = {CSRF_HEADER: api.cookies[CSRF_COOKIE]} if csrf else {}
    return api.post(URL, json=body, headers=headers)


def one(conn, query, **params):
    return conn.execute(text(query), params).scalar_one()


def snapshot(conn, me) -> tuple:
    """Everything the withdrawal may change, for one candidate."""
    return tuple(
        conn.execute(
            text(
                "SELECT c.first_name, c.last_name, c.phone, c.session_id_hash, u.email, "
                "u.password_hash, u.is_active, k.withdrawn_at, a.status, "
                "(SELECT count(*) FROM conversations WHERE candidate_id = c.id), "
                "(SELECT count(*) FROM state_transitions WHERE candidate_id = c.id) "
                "FROM candidates c JOIN users u ON u.id = c.user_id "
                "JOIN consents k ON k.candidate_id = c.id JOIN applications a ON a.candidate_id = c.id "
                "WHERE c.id = :c"
            ),
            {"c": me["candidate"]},
        ).one()
    )


def test_l_endpoint_est_eteint_par_defaut(api, conn, catalog, campaign) -> None:  # noqa: F811
    me = member(conn, catalog, campaign)
    sign_in(api, me)
    avant = snapshot(conn, me)
    assert withdraw(api).status_code == 404
    assert snapshot(conn, me) == avant


def test_le_retrait_anonymise_le_compte_et_garde_le_dossier_sans_identite(
    enabled,
    api,
    conn,
    catalog,
    campaign,  # noqa: F811
) -> None:
    me, autre = member(conn, catalog, campaign), member(conn, catalog, campaign)
    conv = conversation(conn, me)
    conversation(conn, autre)
    rdv = insert(
        conn, "users", email=f"{uuid.uuid4()}@example.com", password_hash="x", role="admin"
    )
    debut = datetime.now(UTC) + timedelta(days=2)
    slot = insert(conn, "interview_slots", published_by=rdv, starts_at=debut,
                  ends_at=debut + timedelta(minutes=30), is_published=True)  # fmt: skip
    appointment = insert(conn, "appointments", slot_id=slot, application_id=me["application"],
                         status="accepted")  # fmt: skip
    sign_in(api, me)
    intact = snapshot(conn, autre)

    reponse = withdraw(api)

    assert reponse.status_code == 200
    assert reponse.json() == {"status": "anonymised"}
    assert NAME not in reponse.text and me["email"] not in reponse.text
    candidat = conn.execute(
        text("SELECT first_name, last_name, phone FROM candidates WHERE id = :c"),
        {"c": me["candidate"]},
    ).one()
    assert tuple(candidat) == (None, None, None)
    user = conn.execute(
        text("SELECT email, password_hash, is_active FROM users WHERE id = :u"), {"u": me["user"]}
    ).one()
    assert user.is_active is False
    assert user.email != me["email"] and user.email.endswith(".invalid")
    assert not verify_password(PASSWORD, user.password_hash)
    assert one(conn, "SELECT withdrawn_at IS NOT NULL FROM consents WHERE id = :i", i=me["consent"])
    # Les conversations et ce qui en dépend ont disparu.
    for table, column in (("conversations", "id"), ("messages", "conversation_id"),
                          ("agent_tool_calls", "conversation_id"),
                          ("agent_confirmations", "conversation_id")):  # fmt: skip
        assert one(conn, f"SELECT count(*) FROM {table} WHERE {column} = :v", v=conv) == 0  # noqa: S608
    # Le dossier reste, abandonné, tracé sans identité ; le rendez-vous à venir est annulé.
    assert (
        one(conn, "SELECT status FROM applications WHERE id = :a", a=me["application"])
        == "ABANDONNE"
    )
    (transition,) = conn.execute(
        text("SELECT from_state, to_state, actor_type, actor_user_id, reason FROM state_transitions "
             "WHERE application_id = :a"), {"a": me["application"]}).all()  # fmt: skip
    assert (transition.from_state, transition.to_state) == ("PREINSCRIT", "ABANDONNE")
    assert transition.actor_user_id == me["user"] and NAME not in (transition.reason or "")
    assert one(conn, "SELECT status FROM appointments WHERE id = :a", a=appointment) == "cancelled"
    # Un seul journal, sans valeur personnelle.
    (audit,) = conn.execute(
        text("SELECT action, reason, details::text FROM audit_logs WHERE entity_id = :c"),
        {"c": me["candidate"]},
    ).all()
    assert audit.action == "consent_withdrawn"
    assert NAME not in str(audit) and me["email"] not in str(audit)
    # Les accès existants sont refusés tout de suite ; l'autre candidat n'a pas bougé.
    assert api.get("/api/v1/applications").status_code == 401
    assert (
        api.post(
            "/api/v1/auth/refresh", headers={CSRF_HEADER: api.cookies.get(CSRF_COOKIE, "")}
        ).status_code
        == 401
    )
    assert (
        api.post(
            "/api/v1/auth/login", json={"email": me["email"], "password": PASSWORD}
        ).status_code
        == 401
    )
    assert snapshot(conn, autre) == intact


def test_l_ordre_des_operations_respecte_les_regles_de_la_base(
    conn,
    session,
    catalog,
    campaign,  # noqa: F811
) -> None:
    """La base impose l'ordre : dossiers abandonnés (RM-03), puis consentement daté, puis identité
    effacée (le déclencheur d'identité refuse l'inverse)."""
    me = member(conn, catalog, campaign)
    principal = Principal(user_id=me["user"], role="candidate", institution_id=None)
    assert consent_withdrawal.withdraw(session, principal, PASSWORD, "RETIRER") == "anonymised"
    with pytest.raises(Exception, match="obligatoires"):  # contrôle : l'ordre inverse est refusé
        conn.execute(text("SAVEPOINT s"))
        conn.execute(
            text("UPDATE consents SET withdrawn_at = NULL WHERE id = :i"), {"i": me["consent"]}
        )
        conn.execute(
            text("UPDATE candidates SET first_name = NULL, last_name = NULL WHERE id = :c"),
            {"c": me["candidate"]},
        )  # noqa: E501


def test_un_second_appel_est_sans_effet(conn, session, catalog, campaign) -> None:  # noqa: F811
    me = member(conn, catalog, campaign)
    principal = Principal(user_id=me["user"], role="candidate", institution_id=None)
    assert consent_withdrawal.withdraw(session, principal, PASSWORD, "RETIRER") == "anonymised"
    apres = snapshot(conn, me)
    audits = one(conn, "SELECT count(*) FROM audit_logs WHERE entity_id = :c", c=me["candidate"])
    assert consent_withdrawal.withdraw(session, principal, "autre", "RETIRER") == "already"
    assert snapshot(conn, me) == apres
    assert (
        one(conn, "SELECT count(*) FROM audit_logs WHERE entity_id = :c", c=me["candidate"])
        == audits
    )


def test_un_mauvais_mot_de_passe_ne_change_rien_et_le_debit_est_limite(
    enabled,
    api,
    conn,
    catalog,
    campaign,  # noqa: F811
) -> None:
    me = member(conn, catalog, campaign)
    conversation(conn, me)
    sign_in(api, me)
    avant = snapshot(conn, me)
    limite = get_settings().rate_limit_login_per_account
    codes = [withdraw(api, {**BODY, "password": "faux"}).status_code for _ in range(limite)]
    assert codes == [401] * limite
    assert snapshot(conn, me) == avant
    assert withdraw(api).status_code == 429  # même avec le bon mot de passe, pendant la fenêtre
    assert snapshot(conn, me) == avant


@pytest.mark.parametrize(
    "corps",
    [{}, {"password": PASSWORD}, {**BODY, "confirmation": "retirer"}, {**BODY, "confirmation": "OUI"},
     {**BODY, "extra": 1}, {"password": "", "confirmation": "RETIRER"}],
)  # fmt: skip
def test_la_confirmation_saisie_est_exigee(enabled, api, conn, catalog, campaign, corps) -> None:  # noqa: F811
    me = member(conn, catalog, campaign)
    sign_in(api, me)
    avant = snapshot(conn, me)
    assert withdraw(api, corps).status_code == 422
    assert snapshot(conn, me) == avant


def test_csrf_authentification_et_role(enabled, api, conn, catalog, campaign) -> None:  # noqa: F811
    me = member(conn, catalog, campaign)
    assert withdraw(api.__class__(app), csrf=False).status_code == 401  # sans session
    sign_in(api, me)
    avant = snapshot(conn, me)
    assert withdraw(api, csrf=False).status_code == 403
    assert snapshot(conn, me) == avant
    staff = member(conn, catalog, campaign, role="admin")
    api.cookies.clear()
    sign_in(api, staff)
    assert withdraw(api).status_code == 403


@pytest.mark.parametrize("state", ["ADMIS", "REFUSE", "INSCRIT"])
def test_un_dossier_decide_bloque_le_retrait_sans_rien_changer(
    enabled,
    api,
    conn,
    catalog,
    campaign,
    state,  # noqa: F811
) -> None:
    """Décision institutionnelle ou juridique non prise : rien n'est appliqué."""
    me = member(conn, catalog, campaign, state)
    conversation(conn, me)
    sign_in(api, me)
    avant = snapshot(conn, me)
    reponse = withdraw(api)
    assert reponse.status_code == 409
    assert snapshot(conn, me) == avant
    assert one(conn, "SELECT count(*) FROM audit_logs WHERE entity_id = :c", c=me["candidate"]) == 0


@pytest.mark.parametrize(
    "state", ["BROUILLON", "ABANDONNE", "ENTRETIEN_REALISE", "COMPLEMENT_DEMANDE"]
)
def test_les_autres_etats_sont_traites(enabled, api, conn, catalog, campaign, state) -> None:  # noqa: F811
    me = member(conn, catalog, campaign, state)
    sign_in(api, me)
    transitions = one(
        conn, "SELECT count(*) FROM state_transitions WHERE candidate_id = :c", c=me["candidate"]
    )
    assert withdraw(api).status_code == 200
    attendu = state if state in ("BROUILLON", "ABANDONNE") else "ABANDONNE"
    assert (
        one(conn, "SELECT status FROM applications WHERE id = :a", a=me["application"]) == attendu
    )
    ajoutees = (
        one(
            conn,
            "SELECT count(*) FROM state_transitions WHERE candidate_id = :c",
            c=me["candidate"],
        )
        - transitions
    )
    assert ajoutees == (0 if state in ("BROUILLON", "ABANDONNE") else 1)
    assert one(conn, "SELECT first_name IS NULL FROM candidates WHERE id = :c", c=me["candidate"])


def test_une_erreur_en_cours_de_route_annule_tout(
    conn, session, catalog, campaign, monkeypatch
) -> None:  # noqa: F811
    me = member(conn, catalog, campaign)
    conversation(conn, me)
    avant = snapshot(conn, me)
    principal = Principal(user_id=me["user"], role="candidate", institution_id=None)

    def boom(*_args, **_kwargs):
        raise RuntimeError("panne")

    monkeypatch.setattr(consent_withdrawal, "_anonymise_user", boom)
    with pytest.raises(RuntimeError):
        consent_withdrawal.withdraw(session, principal, PASSWORD, "RETIRER")
    session.rollback()
    assert snapshot(conn, me) == avant
    assert one(conn, "SELECT count(*) FROM audit_logs WHERE entity_id = :c", c=me["candidate"]) == 0


def test_le_retrait_de_consentement_ne_change_pas_le_desistement(
    api, conn, catalog, campaign
) -> None:  # noqa: F811
    """E3-A reste un désistement : le compte, le consentement et l'identité sont conservés."""
    me = member(conn, catalog, campaign)
    sign_in(api, me)
    headers = {CSRF_HEADER: api.cookies[CSRF_COOKIE]}
    reponse = api.post(
        f"/api/v1/applications/{me['application']}/withdraw",
        json={"confirm": True},
        headers=headers,
    )
    assert reponse.status_code == 200
    ligne = snapshot(conn, me)
    assert ligne[0] == NAME and ligne[6] is True and ligne[7] is None
