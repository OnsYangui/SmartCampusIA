"""E2 — La conservation des conversations des visiteurs anonymes (commande de maintenance).

La commande est un programme à part : aucune route HTTP, aucune planification. Par défaut elle
compte sans rien supprimer ; `--apply` est nécessaire pour supprimer.
"""

import hashlib
import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Connection, text
from sqlalchemy.orm import Session

from app import retention
from app.core.config import get_settings
from app.main import app
from tests.factories import insert


@pytest.fixture
def session(conn: Connection) -> Iterator[Session]:
    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
        yield session


def _personne(conn: Connection, jours: int, compte: bool = False) -> tuple[uuid.UUID, uuid.UUID]:
    """Un visiteur (ou un candidat connecté) inactif depuis `jours`, avec une conversation."""
    user = None
    if compte:
        user = insert(
            conn, "users", email=f"{uuid.uuid4()}@example.com", password_hash="x", role="candidate"
        )
    candidat = insert(
        conn,
        "candidates",
        user_id=user,
        session_id_hash=hashlib.sha256(uuid.uuid4().bytes).hexdigest(),
    )
    conn.execute(
        text("UPDATE candidates SET last_activity_at = :t WHERE id = :id"),
        {"t": datetime.now(UTC) - timedelta(days=jours), "id": candidat},
    )
    conversation = insert(conn, "conversations", candidate_id=candidat)
    for sender in ("candidate", "assistant"):
        insert(conn, "messages", conversation_id=conversation, sender=sender, content="bonjour")
    insert(conn, "agent_tool_calls", conversation_id=conversation, tool="x", outcome="ok",
           arguments=json.dumps({}), arguments_hash="h")  # fmt: skip
    return candidat, conversation


def _attente(conn: Connection, conversation, minutes: int) -> uuid.UUID:
    dossier = json.dumps({"action": "soumettre", "valeurs": {"city": "Bizerte"}, "lignes": []})
    return insert(
        conn,
        "agent_confirmations",
        conversation_id=conversation,
        tool="preinscrire",
        arguments=dossier,
        summary=json.dumps({"action": "soumettre", "lignes": [{"valeur": "Bizerte"}]}),
        expires_at=datetime.now(UTC) + timedelta(minutes=minutes),
    )


def _existe(conn: Connection, table: str, cle: str, valeur) -> bool:
    return bool(
        conn.execute(text(f"SELECT 1 FROM {table} WHERE {cle} = :v"), {"v": valeur}).scalar()
    )


def _nombre(conn: Connection, table: str) -> int:
    return conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()


def test_par_defaut_la_commande_ne_supprime_rien(conn, session) -> None:
    _, conversation = _personne(conn, 40)
    _attente(conn, conversation, 5)
    avant = {t: _nombre(conn, t) for t in ("candidates", "conversations", "messages")}
    rapport = retention.run(session, days=30)
    assert rapport.apply is False
    assert (rapport.eligible_visitors, rapport.messages, rapport.confirmations) == (1, 2, 1)
    assert {t: _nombre(conn, t) for t in avant} == avant
    assert not retention.parse([]).apply  # le drapeau est explicite


def test_apply_supprime_le_visiteur_expire_et_ses_donnees(conn, session) -> None:
    candidat, conversation = _personne(conn, 40)
    attente = _attente(conn, conversation, 5)
    rapport = retention.run(session, days=30, apply=True)
    assert rapport.deleted_visitors == 1
    for table, cle, valeur in (
        ("candidates", "id", candidat),
        ("conversations", "id", conversation),
        ("messages", "conversation_id", conversation),
        ("agent_tool_calls", "conversation_id", conversation),
        ("agent_confirmations", "id", attente),
    ):
        assert not _existe(conn, table, cle, valeur), table


def test_un_visiteur_recent_est_garde(conn, session) -> None:
    candidat, conversation = _personne(conn, 29)
    assert retention.run(session, days=30, apply=True).deleted_visitors == 0
    assert _existe(conn, "candidates", "id", candidat)
    assert _existe(conn, "messages", "conversation_id", conversation)


def test_un_candidat_connecte_n_est_jamais_supprime(conn, session) -> None:
    candidat, conversation = _personne(conn, 400, compte=True)
    rapport = retention.run(session, days=30, apply=True)
    assert rapport.eligible_visitors == 0
    assert _existe(conn, "candidates", "id", candidat)
    assert _existe(conn, "messages", "conversation_id", conversation)


@pytest.mark.parametrize("dependance", ["consents", "profiles"])
def test_un_visiteur_avec_un_dossier_est_protege(conn, session, dependance) -> None:
    candidat, conversation = _personne(conn, 40)
    if dependance == "consents":
        insert(conn, "consents", candidate_id=candidat, text_version="v1",
               accepted_at=datetime.now(UTC))  # fmt: skip
    else:
        insert(conn, "profiles", candidate_id=candidat)
    rapport = retention.run(session, days=30, apply=True)
    assert (rapport.eligible_visitors, rapport.protected_visitors) == (0, 1)
    assert _existe(conn, "candidates", "id", candidat)
    assert _existe(conn, "messages", "conversation_id", conversation)


def test_la_commande_est_idempotente(conn, session) -> None:
    _personne(conn, 40)
    assert retention.run(session, days=30, apply=True).deleted_visitors == 1
    deuxieme = retention.run(session, days=30, apply=True)
    assert (deuxieme.deleted_visitors, deuxieme.messages, deuxieme.expired_confirmations) == (
        0,
        0,
        0,
    )


def test_une_demande_perimee_d_un_candidat_connecte_est_close_et_effacee(conn, session) -> None:
    _, conversation = _personne(conn, 1, compte=True)
    perimee, valide = _attente(conn, conversation, -10), _attente(conn, conversation, 5)
    assert retention.run(session, days=30).expired_confirmations == 1  # simulation
    assert (
        conn.execute(
            text("SELECT status FROM agent_confirmations WHERE id = :i"), {"i": perimee}
        ).scalar_one()
        == "en_attente"
    )
    retention.run(session, days=30, apply=True)
    ligne = conn.execute(
        text("SELECT status, arguments, summary FROM agent_confirmations WHERE id = :i"),
        {"i": perimee},
    ).one()
    assert ligne.status == "expiree"
    assert "Bizerte" not in json.dumps([ligne.arguments, ligne.summary])
    assert (
        conn.execute(
            text("SELECT status FROM agent_confirmations WHERE id = :i"), {"i": valide}
        ).scalar_one()
        == "en_attente"
    )


def test_le_rapport_ne_contient_que_des_nombres(conn, session) -> None:
    _personne(conn, 40)
    rapport = retention.run(session, days=30)
    assert all(isinstance(v, int | bool) for v in vars(rapport).values())
    texte = retention.afficher(rapport)
    assert "Bizerte" not in texte
    assert "simulation" in texte.lower()


def test_la_duree_ne_peut_pas_couper_une_session_encore_valide(session) -> None:
    jours = get_settings().session_max_lifetime_days
    with pytest.raises(ValueError):
        retention.run(session, days=jours - 1, apply=True)
    with pytest.raises(ValueError):
        retention.run(session, days=0)


def test_la_duree_par_defaut_vient_de_la_configuration() -> None:
    assert get_settings().visitor_retention_days == 30
    assert retention.parse([]).days == get_settings().visitor_retention_days


def test_aucune_route_http_n_expose_la_conservation() -> None:
    assert not [r for r in app.routes if "retention" in getattr(r, "path", "")]
