# ruff: noqa: F811, E501
"""E3-B5a — Le suivi des candidats ne montre plus les champs personnels d'un consentement retiré.

Masqués pour un consentement retiré : langue préférée, matières et centres d'intérêt, projet
professionnel, section / moyenne / année du bac. Conservés : état, formation, campagne, transitions,
rendez-vous, recommandation (score) et tous les comptes. Un filtre sur la section du bac ne
retrouve pas un candidat dont la valeur est masquée.
"""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from tests.factories import insert
from tests.test_follow_up import URL, board, campaigns, login, manager  # noqa: F401

MASKED = ("preferred_language", "preferred_subjects", "interests", "career_goals", "bac_section", "bac_average", "bac_year")  # fmt: skip


def profile(conn: Connection, candidate: uuid.UUID) -> None:
    conn.execute(text("UPDATE candidates SET preferred_language = 'ar-TN' WHERE id = :c"), {"c": candidate})  # fmt: skip
    insert(conn, "profiles", candidate_id=candidate, bac_section="Mathématiques", bac_average=15.25, bac_year=2025, preferred_subjects=["maths"], interests=["robotique"], career_goals="Devenir ingénieur")  # fmt: skip


def withdraw(conn: Connection, candidate: uuid.UUID) -> None:
    conn.execute(text("UPDATE consents SET withdrawn_at = now() WHERE candidate_id = :c"), {"c": candidate})  # fmt: skip


@pytest.fixture
def withdrawn(conn: Connection, board, catalog) -> dict[str, uuid.UUID]:
    """Nour (application + recommendation) withdrew; Mehdi and the visitor keep the same data."""
    insert(conn, "recommendations", candidate_id=board["nour"], program_id=catalog["info"], score=75, justification="Contenu effacé (retrait du consentement)")  # fmt: skip
    for key in ("nour", "mehdi"):
        profile(conn, board[key])
    conn.execute(text("UPDATE profiles SET bac_section = 'Mathématiques' WHERE candidate_id = :c"), {"c": board["visitor"]})  # fmt: skip
    withdraw(conn, board["nour"])
    return board


def test_le_detail_masque_les_champs_personnels(manager: TestClient, withdrawn) -> None:
    body = manager.get(f"{URL}/applications/{withdrawn['nour_app']}").json()

    assert {name: body[name] for name in MASKED} == dict.fromkeys(MASKED)
    # What the follow-up needs stays: state, programme, campaign, consent, history.
    assert body["status"] == "PREINSCRIT" and body["program"]["code"]
    assert body["campaign_name"] and body["consent_version"] == "v1" and body["history"] is not None
    assert body["candidate_id"] == str(withdrawn["nour"])


def test_le_detail_d_un_candidat_actif_est_inchange(manager: TestClient, withdrawn) -> None:
    body = manager.get(f"{URL}/applications/{withdrawn['mehdi_app']}").json()

    assert (body["preferred_language"], body["interests"], body["preferred_subjects"], body["career_goals"]) == ("ar-TN", ["robotique"], ["maths"], "Devenir ingénieur")  # fmt: skip
    assert (body["bac_section"], float(body["bac_average"]), body["bac_year"]) == ("Mathématiques", 15.25, 2025)  # fmt: skip
    assert body["appointments"] and body["history"]


def test_la_liste_des_profils_masque_la_langue_et_le_bac(manager: TestClient, withdrawn) -> None:
    rows = {row["candidate_id"]: row for row in manager.get(f"{URL}/profiles").json()["items"]}

    nour = rows[str(withdrawn["nour"])]
    assert (nour["preferred_language"], nour["bac_section"], nour["bac_average"]) == (
        None,
        None,
        None,
    )
    assert (nour["status"], nour["application_status"], float(nour["recommendation"]["score"])) == ("VISITEUR", "PREINSCRIT", 75)  # fmt: skip
    visitor = rows[str(withdrawn["visitor"])]
    assert (visitor["bac_section"], float(visitor["bac_average"])) == ("Mathématiques", 13.5)


def test_un_filtre_ne_retrouve_pas_une_valeur_masquee(manager: TestClient, withdrawn) -> None:
    found = manager.get(f"{URL}/profiles", params={"bac_section": "Mathématiques"}).json()

    ids = {row["candidate_id"] for row in found["items"]}
    assert str(withdrawn["nour"]) not in ids  # her hidden section would otherwise be revealed
    assert str(withdrawn["visitor"]) in ids and found["total"] == len(ids) == 1


def test_les_comptes_restent_complets(manager: TestClient, withdrawn) -> None:
    assert manager.get(f"{URL}/profiles").json()["total"] == 2  # the visitor and Nour
    summary = manager.get(f"{URL}/summary").json()
    assert summary["profiles"] == 2 and summary["by_status"]["PREINSCRIT"] == 1
    assert manager.get(f"{URL}/applications", params={"status": "PREINSCRIT"}).json()["total"] == 1


def test_un_autre_etablissement_ne_voit_toujours_rien(
    api: TestClient, login, catalog, withdrawn
) -> None:
    login("academic_manager", catalog["isb"])

    assert api.get(f"{URL}/applications/{withdrawn['nour_app']}").status_code == 404
