"""SA-67 — API de configuration des outils et des sources autorisés pour l'agent."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text
from sqlalchemy.orm import Session

from app.agent import configuration
from app.agent.outils import OUTILS, SOURCES
from app.api.security import Principal, get_principal
from app.main import app
from tests.factories import insert

URL = "/api/v1/agent/configuration"


def _agir_en_tant_que(role: str, institution: uuid.UUID | None, user: uuid.UUID) -> None:
    principal = Principal(user_id=user, role=role, institution_id=institution)
    app.dependency_overrides[get_principal] = lambda: principal


@pytest.fixture(autouse=True)
def _sans_identite() -> Iterator[None]:
    yield
    app.dependency_overrides.pop(get_principal, None)


@pytest.fixture
def responsable(conn: Connection, catalog) -> uuid.UUID:
    user = insert(
        conn,
        "users",
        email="responsable@iit.example",
        password_hash="x",
        role="academic_manager",
        institution_id=catalog["iit"],
    )
    _agir_en_tant_que("academic_manager", catalog["iit"], user)
    return user


def _outil(corps: dict, code: str) -> dict:
    return next(o for o in corps["tools"] if o["code"] == code)


def _source(corps: dict, code: str) -> dict:
    return next(s for s in corps["sources"] if s["code"] == code)


def _audits(conn: Connection) -> list[dict]:
    return list(
        conn.execute(
            text(
                "SELECT actor_user_id, details FROM audit_logs "
                "WHERE entity_type = 'agent_configuration' ORDER BY created_at"
            )
        ).mappings()
    )


def test_par_defaut_tous_les_outils_et_sources_sont_autorises(api: TestClient, responsable) -> None:
    corps = api.get(URL).json()
    assert [o["code"] for o in corps["tools"]] == list(OUTILS)
    assert [s["code"] for s in corps["sources"]] == list(SOURCES)
    assert all(o["enabled"] and o["usable"] for o in corps["tools"])
    assert all(s["enabled"] for s in corps["sources"])
    assert corps["updated_at"] is None
    frais = _outil(corps, "frais_formation")
    assert frais["source"] == "catalogue"
    assert frais["roles"] == ["candidat", "visiteur"]
    assert frais["writes"] is False
    assert "frais_formation" in _source(corps, "catalogue")["tools"]


def test_retirer_un_outil_est_enregistre_et_trace(
    api: TestClient, conn: Connection, responsable
) -> None:
    reponse = api.patch(URL, json={"tools": {"frais_formation": False}})
    assert reponse.status_code == 200
    frais = _outil(reponse.json(), "frais_formation")
    assert (frais["enabled"], frais["usable"]) == (False, False)
    assert reponse.json()["updated_at"] is not None
    assert _outil(api.get(URL).json(), "frais_formation")["enabled"] is False
    assert _audits(conn) == [
        {
            "actor_user_id": responsable,
            "details": {
                "changements": [
                    {"type": "tool", "code": "frais_formation", "avant": True, "apres": False}
                ]
            },
        }
    ]


def test_une_demande_sans_changement_n_ajoute_rien_a_l_audit(
    api: TestClient, conn: Connection, responsable
) -> None:
    api.patch(URL, json={"tools": {"frais_formation": False}})
    api.patch(URL, json={"tools": {"frais_formation": False}})
    assert len(_audits(conn)) == 1
    api.patch(URL, json={"tools": {"frais_formation": True}})
    assert _outil(api.get(URL).json(), "frais_formation")["enabled"] is True
    assert len(_audits(conn)) == 2


def test_couper_une_source_rend_ses_outils_inutilisables(api: TestClient, responsable) -> None:
    corps = api.patch(URL, json={"sources": {"catalogue": False}}).json()
    assert _source(corps, "catalogue")["enabled"] is False
    for code in ("rechercher_formations", "conditions_admission", "frais_formation"):
        assert (_outil(corps, code)["enabled"], _outil(corps, code)["usable"]) == (True, False)
    assert _outil(corps, "rechercher_documents")["usable"] is True


@pytest.mark.parametrize(
    "corps",
    [
        {"tools": {"outil_invente": False}},
        {"sources": {"internet": True}},
        {},
        {"tools": {}, "sources": {}},
        {"tools": {"frais_formation": "peut-être"}},
        {"tools": {"frais_formation": False}, "role": "admin"},
    ],
)
def test_une_demande_invalide_est_refusee(api: TestClient, conn, responsable, corps) -> None:
    assert api.patch(URL, json=corps).status_code == 422
    assert _audits(conn) == []


def test_l_administrateur_peut_aussi_regler_l_agent(api: TestClient, conn: Connection) -> None:
    user = insert(conn, "users", email="admin@example.com", password_hash="x", role="admin")
    _agir_en_tant_que("admin", None, user)
    assert api.patch(URL, json={"sources": {"documents": False}}).status_code == 200


@pytest.mark.parametrize("role", ["candidate", "interview_manager"])
def test_reserve_aux_responsables_et_administrateurs(api: TestClient, catalog, role) -> None:
    _agir_en_tant_que(role, catalog["iit"] if role != "candidate" else None, uuid.uuid4())
    assert api.get(URL).status_code == 403
    assert api.patch(URL, json={"tools": {"frais_formation": False}}).status_code == 403


def test_sans_connexion_la_configuration_est_inaccessible(api: TestClient) -> None:
    assert api.get(URL).status_code == 401


def test_le_backend_lit_la_configuration_pour_decider(conn: Connection, responsable) -> None:
    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
        principal = Principal(user_id=responsable, role="academic_manager", institution_id=None)
        config = configuration.modifier(
            session, principal, {"conditions_admission": False}, {"documents": False}
        )
        assert not config.utilisable("conditions_admission")
        assert not config.utilisable("rechercher_documents")
        assert config.utilisable("rechercher_formations")
        assert not config.utilisable("outil_invente")
        assert configuration.lire(session) == config
