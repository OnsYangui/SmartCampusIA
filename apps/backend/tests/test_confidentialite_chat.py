"""E1 — Les réponses au formulaire de préinscription ne sont pas conservées dans les messages.

Les valeurs ne vivent que dans `conversations.agent_procedure` (la démarche en cours) puis dans le
dossier confirmé. L'historique du chat, relu par l'agent, n'en garde que la trace d'une réponse.
"""

import hashlib
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, select, text
from sqlalchemy.orm import Session

from app.api.routes.chat import get_query_embedder
from app.api.visitor import get_chat_owner
from app.core.config import get_settings
from app.core.db import get_session
from app.main import app
from app.models import Candidate, Conversation, Message
from app.services.memory import get_context
from tests.factories import insert, open_campaign
from tests.test_agent_routeur import Faux, route

MASQUE = "[Réponse au formulaire"
VALEURS = ("Wafa", "Trabelsi", "03/11/2005", "98 765 432", "Bizerte", "Gabès")


@pytest.fixture
def session(conn: Connection) -> Iterator[Session]:
    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
        yield session


@pytest.fixture
def candidat(conn, session, catalog) -> tuple[Candidate, uuid.UUID]:
    """Un candidat connecté dont la fiche est vide : le formulaire pose toutes ses questions."""
    open_campaign(conn, catalog["iit"])
    user = insert(
        conn, "users", email=f"{uuid.uuid4()}@example.com", password_hash="x", role="candidate"
    )
    jeton = hashlib.sha256(uuid.uuid4().bytes).hexdigest()
    candidat = insert(conn, "candidates", user_id=user, session_id_hash=jeton)
    conversation = insert(conn, "conversations", candidate_id=candidat)
    return session.get_one(Candidate, candidat), conversation


@pytest.fixture
def chat(api: TestClient, session: Session, candidat, monkeypatch) -> Iterator[TestClient]:
    reglages = get_settings().model_copy(update={"agent_enabled": True})
    app.dependency_overrides[get_settings] = lambda: reglages
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_chat_owner] = lambda: candidat[0]
    app.dependency_overrides[get_query_embedder] = lambda: None
    Faux(monkeypatch, route("preinscrire", formation="licence info"))
    yield api
    for dependance in (get_settings, get_chat_owner, get_query_embedder):
        app.dependency_overrides.pop(dependance, None)


def _dire(chat, candidat, texte: str) -> dict:
    reponse = chat.post(
        "/api/v1/chat", json={"conversation_id": str(candidat[1]), "message": texte}
    )
    assert reponse.status_code == 200, reponse.text
    return reponse.json()


def _messages(session: Session, candidat, sender: str = "candidate") -> list[str]:
    session.expire_all()
    return list(
        session.scalars(
            select(Message.content)
            .where(Message.conversation_id == candidat[1], Message.sender == sender)
            .order_by(Message.created_at)
        )
    )


def _etat(session: Session, candidat) -> dict | None:
    session.expire_all()
    return session.get_one(Conversation, candidat[1]).agent_procedure


def _jusqu_au_recap(chat, candidat) -> dict:
    _dire(chat, candidat, "Inscris-moi en licence info")
    for reponse in ("Wafa", "Trabelsi", "03/11/2005", "98 765 432", "Bizerte", "bac maths", "14,5"):
        _dire(chat, candidat, reponse)
    return _dire(chat, candidat, "2026")


def test_les_reponses_du_formulaire_ne_sont_pas_conservees_dans_les_messages(
    chat, session, candidat
) -> None:
    corps = _jusqu_au_recap(chat, candidat)
    assert corps["confirmation"] is not None  # le formulaire va jusqu'au bout
    tout = _messages(session, candidat) + _messages(session, candidat, "assistant")
    assert not [m for m in tout if any(v in m for v in VALEURS)], tout
    masques = [m for m in _messages(session, candidat) if m.startswith(MASQUE)]
    assert len(masques) == 8  # une trace par réponse, sans la valeur


def test_la_demande_initiale_reste_lisible(chat, session, candidat) -> None:
    _dire(chat, candidat, "Inscris-moi en licence info")
    assert _messages(session, candidat) == ["Inscris-moi en licence info"]


def test_les_valeurs_restent_dans_la_demarche_et_le_recapitulatif(chat, session, candidat) -> None:
    corps = _jusqu_au_recap(chat, candidat)
    lignes = {
        ligne["champ"]: ligne["valeur"]
        for ligne in corps["confirmation"]["recapitulatif"]["lignes"]
    }
    assert (lignes["first_name"], lignes["city"]) == ("Wafa", "Bizerte")
    assert _etat(session, candidat)["valeurs"]["city"] == "Bizerte"


def test_une_correction_n_est_pas_conservee_et_s_applique(chat, session, candidat) -> None:
    _jusqu_au_recap(chat, candidat)
    corps = _dire(chat, candidat, "ville : Gabès")
    lignes = {
        ligne["champ"]: ligne["valeur"]
        for ligne in corps["confirmation"]["recapitulatif"]["lignes"]
    }
    assert lignes["city"] == "Gabès"
    assert not [m for m in _messages(session, candidat) if "Gabès" in m]
    assert _messages(session, candidat)[-1].startswith(MASQUE)


def _avancer(chat, candidat, *reponses: str) -> None:
    _dire(chat, candidat, "Inscris-moi en licence info")
    for reponse in reponses:
        _dire(chat, candidat, reponse)


def _aucune_valeur(session, candidat) -> None:
    tout = _messages(session, candidat) + _messages(session, candidat, "assistant")
    assert not [m for m in tout if any(v in m for v in VALEURS)], tout


def test_une_reponse_avec_un_point_d_interrogation_est_masquee(chat, session, candidat) -> None:
    _avancer(chat, candidat, "Wafa", "Trabelsi", "03/11/2005")  # le téléphone est attendu
    _dire(chat, candidat, "mon numéro est 98 765 432 ?")
    assert _messages(session, candidat)[-1].startswith(MASQUE)
    assert _etat(session, candidat)["champ"] == "phone"  # non comprise : la question est reposée
    _aucune_valeur(session, candidat)


def test_une_reponse_de_plus_de_cent_caracteres_est_masquee(chat, session, candidat) -> None:
    _avancer(chat, candidat, "Wafa", "Trabelsi", "03/11/2005", "98 765 432")  # la ville
    longue = "J'habite à Bizerte depuis des années, près du centre-ville, dans un quartier calme "
    _dire(chat, candidat, longue + "et tout près du lycée où j'ai passé mon baccalauréat")
    assert _messages(session, candidat)[-1].startswith(MASQUE)
    _aucune_valeur(session, candidat)


def test_une_reponse_refusee_est_masquee_et_la_question_est_reposee(
    chat, session, candidat
) -> None:
    _avancer(chat, candidat, "Wafa", "Trabelsi")  # la date de naissance
    corps = _dire(chat, candidat, "03/11/2005 ou 04/11/2005 ?")
    assert "naissance" in corps["message"].lower() or corps["status"] == "clarification"
    assert _etat(session, candidat)["champ"] == "birth_date"
    assert _messages(session, candidat)[-1].startswith(MASQUE)
    _aucune_valeur(session, candidat)


def test_une_question_pendant_le_formulaire_est_masquee_sans_changer_la_demarche(
    chat, session, candidat
) -> None:
    _avancer(chat, candidat, "Wafa")  # le nom est attendu
    avant = _etat(session, candidat)
    _dire(chat, candidat, "Quels sont les frais ?")
    apres = _etat(session, candidat)
    assert _messages(session, candidat)[-1].startswith(MASQUE)  # rien ne dit que c'est anodin
    assert (apres["champ"], apres["valeurs"]) == (avant["champ"], avant["valeurs"])
    assert "Quels sont les frais" not in " ".join(apres["valeurs"].values())


def test_une_correction_longue_est_masquee(chat, session, candidat) -> None:
    _jusqu_au_recap(chat, candidat)
    _dire(chat, candidat, "ville : Gabès, rue des Orangers numéro douze, près de la grande mosquée,"
          " code postal trois mille, appartement trois au deuxième étage")  # fmt: skip
    assert _messages(session, candidat)[-1].startswith(MASQUE)
    _aucune_valeur(session, candidat)


def test_le_meme_message_envoye_deux_fois_reste_masque(chat, session, candidat) -> None:
    _avancer(chat, candidat, "Wafa", "Trabelsi", "03/11/2005")
    for _ in range(2):
        _dire(chat, candidat, "mon numéro est 98 765 432 ?")
    assert all(m.startswith(MASQUE) for m in _messages(session, candidat)[1:])
    _aucune_valeur(session, candidat)


def test_ni_la_trace_des_outils_ni_les_journaux_ne_gardent_les_valeurs(
    chat, session, candidat, caplog
) -> None:
    caplog.set_level("DEBUG")
    _avancer(chat, candidat, "Wafa", "Trabelsi", "03/11/2005")
    _dire(chat, candidat, "mon numéro est 98 765 432 ?")
    traces = session.execute(text("SELECT arguments::text FROM agent_tool_calls")).scalars().all()
    assert not [t for t in traces if any(v in t for v in VALEURS)]
    assert not [m for m in caplog.messages if any(v in m for v in VALEURS)]


def test_annuler_reste_lisible_et_arrete_la_demarche(chat, session, candidat) -> None:
    _dire(chat, candidat, "Inscris-moi en licence info")
    _dire(chat, candidat, "Wafa")
    _dire(chat, candidat, "annuler")
    assert _messages(session, candidat)[-1] == "annuler"
    assert _etat(session, candidat) is None


def test_le_resume_et_le_contexte_du_modele_sans_valeurs(chat, session, candidat) -> None:
    _jusqu_au_recap(chat, candidat)
    contexte = get_context(session, session.get_one(Conversation, candidat[1]), get_settings())
    texte = " ".join([contexte["summary"] or "", *(m["content"] for m in contexte["messages"])])
    assert not [v for v in VALEURS if v in texte], texte
    assert MASQUE not in (contexte["summary"] or "")  # un résumé de questions, pas de réponses


def test_une_conversation_ordinaire_est_conservee_telle_quelle(
    chat, session, candidat, monkeypatch
) -> None:
    Faux(monkeypatch, route("conditions_admission", formation="licence info"))
    _dire(chat, candidat, "Quel bac pour la licence info ?")
    assert _messages(session, candidat) == ["Quel bac pour la licence info ?"]
