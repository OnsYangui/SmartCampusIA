# ruff: noqa: F811, E501
"""E3-B3.1 — Plus de génération ni de régénération de rapport d'entretien après le retrait du
consentement : la régénération écraserait l'historique d'évaluation avec les réponses effacées."""

import json

from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.services import interview_evaluation as service
from tests.test_interview_reports import URL, fake_agent, login, staff, user, world  # noqa: F401

NAME = "Ines"


def withdraw_consent(conn: Connection, world) -> None:
    conn.execute(
        text("UPDATE consents SET withdrawn_at = now() WHERE candidate_id = "
             "(SELECT a.candidate_id FROM interview_sessions s "
             "JOIN applications a ON a.id = s.application_id WHERE s.id = :i)"),
        {"i": world["interview"]},
    )  # fmt: skip


def stored(conn: Connection, world) -> list:
    return conn.execute(
        text("SELECT * FROM interview_reports WHERE session_id = :i"), {"i": world["interview"]}
    ).all()


def test_une_regeneration_apres_retrait_est_refusee_et_le_rapport_reste(
    staff: TestClient, conn, world, monkeypatch
) -> None:
    calls = fake_agent(monkeypatch, notes=[8, 4, 5, 5])
    assert staff.post(f"{URL}/{world['interview']}").status_code == 201
    avant, appels = stored(conn, world), len(calls)
    withdraw_consent(conn, world)

    reponse = staff.post(f"{URL}/{world['interview']}?regenerate=true")

    assert reponse.status_code == 409
    assert len(calls) == appels  # le modèle n'est même pas appelé
    assert stored(conn, world) == avant


def test_sans_rapport_aucun_rapport_n_est_cree_apres_retrait(
    staff: TestClient, conn, world, monkeypatch
) -> None:
    calls = fake_agent(monkeypatch, notes=[8, 4])
    withdraw_consent(conn, world)

    assert staff.post(f"{URL}/{world['interview']}").status_code == 409
    assert calls == [] and stored(conn, world) == []


def test_un_candidat_actif_garde_le_comportement_actuel(
    staff: TestClient, conn, world, monkeypatch
) -> None:
    fake_agent(monkeypatch, notes=[8, 4, 6, 6])
    assert staff.post(f"{URL}/{world['interview']}").status_code == 201
    assert staff.post(f"{URL}/{world['interview']}").status_code == 200
    assert staff.post(f"{URL}/{world['interview']}?regenerate=true").status_code == 200


def test_le_rapport_existant_reste_lisible_apres_retrait(
    staff: TestClient, conn, world, monkeypatch
) -> None:
    fake_agent(monkeypatch, notes=[8, 4])
    assert staff.post(f"{URL}/{world['interview']}").status_code == 201
    withdraw_consent(conn, world)

    assert staff.get(f"{URL}/{world['interview']}").status_code == 200
    assert staff.get(URL).status_code == 200
    # Relire par POST sans régénérer ne modifie rien.
    assert staff.post(f"{URL}/{world['interview']}").status_code == 200


def test_les_acces_non_autorises_restent_inchanges(
    api: TestClient, login, conn, world, monkeypatch
) -> None:
    fake_agent(monkeypatch, notes=[8, 4])
    withdraw_consent(conn, world)
    login(user(conn, "interview_manager", world["isb"]), "interview_manager", world["isb"])
    # Autre établissement : 404 comme avant, sans révéler l'état du consentement.
    assert api.post(f"{URL}/{world['interview']}?regenerate=true").status_code == 404
    login(world["user_ines"], "candidate")
    assert api.post(f"{URL}/{world['interview']}").status_code == 403


def test_l_erreur_ne_contient_aucune_valeur_personnelle(
    staff: TestClient, conn, world, monkeypatch
) -> None:
    fake_agent(monkeypatch, notes=[8, 4])
    withdraw_consent(conn, world)
    reponse = staff.post(f"{URL}/{world['interview']}")
    assert reponse.status_code == 409
    assert not any(v in reponse.text for v in (NAME, "Exemple"))
    assert conn.execute(text("SELECT count(*) FROM audit_logs")).scalar_one() == 0


def test_un_retrait_pendant_la_generation_ne_cree_ni_n_ecrase_rien(
    staff: TestClient, conn, world, monkeypatch
) -> None:
    """Le retrait survient entre deux appels au modèle : à l'enregistrement, la garde refuse."""
    # Sans rapport : rien n'est créé.
    appels = []

    async def ask_model(settings, item) -> str:
        appels.append(item)
        withdraw_consent(conn, world)  # le retrait est validé pendant l'évaluation
        return json.dumps({"criteres": [{"id": c["id"], "note": 5, "justification": "ok"} for c in item.criteria],
                           "point_fort": "x", "difficulte": "y", "fiable": True, "raison": ""})  # fmt: skip

    monkeypatch.setattr(service, "ask_model", ask_model)
    assert staff.post(f"{URL}/{world['interview']}").status_code == 409
    assert appels and stored(conn, world) == []


def test_un_retrait_pendant_la_regeneration_laisse_le_rapport_intact(
    staff: TestClient, conn, world, monkeypatch
) -> None:
    fake_agent(monkeypatch, notes=[8, 4])
    assert staff.post(f"{URL}/{world['interview']}").status_code == 201
    avant = stored(conn, world)

    async def ask_model(settings, item) -> str:
        withdraw_consent(conn, world)
        return json.dumps({"criteres": [{"id": c["id"], "note": 1, "justification": "ok"} for c in item.criteria],
                           "point_fort": "x", "difficulte": "y", "fiable": True, "raison": ""})  # fmt: skip

    monkeypatch.setattr(service, "ask_model", ask_model)
    # Le retrait n'étant pas encore validé au contrôle initial, la régénération démarre...
    # ...mais l'enregistrement final la refuse.
    reponse = staff.post(f"{URL}/{world['interview']}?regenerate=true")
    assert reponse.status_code == 409
    assert stored(conn, world) == avant
