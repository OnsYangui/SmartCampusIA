"""SA-63 — Permissions, limites d'appels et confirmation explicite avant toute écriture."""

import hashlib
import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, select, text
from sqlalchemy.orm import Session

from app.agent import outils, securite
from app.agent.configuration import Configuration, lire
from app.api.visitor import get_chat_owner
from app.core.config import get_settings
from app.core.db import get_session
from app.main import app
from app.models import AgentConfirmation, AgentToolCall, Application, Candidate
from tests.factories import insert, open_campaign


@pytest.fixture
def session(conn: Connection) -> Iterator[Session]:
    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
        yield session


def _candidat(conn: Connection, compte: bool) -> tuple[uuid.UUID, uuid.UUID]:
    """Un visiteur anonyme ou un candidat connecté, avec sa conversation."""
    user = None
    if compte:
        user = insert(
            conn, "users", email=f"{uuid.uuid4()}@example.com", password_hash="x", role="candidate"
        )
    jeton = hashlib.sha256(uuid.uuid4().bytes).hexdigest()
    candidat = insert(conn, "candidates", user_id=user, session_id_hash=jeton)
    if compte:  # SA-76 : le formulaire est déjà rempli, seule la formation reste à choisir
        conn.execute(
            text(
                "UPDATE candidates SET first_name = 'Ines', last_name = 'Ben Salah', "
                "phone = '22 333 444', birth_date = '2007-05-14', city = 'Sousse' WHERE id = :id"
            ),
            {"id": candidat},
        )
        insert(
            conn,
            "profiles",
            candidate_id=candidat,
            bac_section="Mathématiques",
            bac_average=14.5,
            bac_year=2026,
        )
    conversation = insert(conn, "conversations", candidate_id=candidat)
    return candidat, conversation


@pytest.fixture
def visiteur(conn: Connection, session: Session, catalog) -> securite.Acteur:
    candidat, conversation = _candidat(conn, compte=False)
    return securite.Acteur(session.get_one(Candidate, candidat), conversation)


@pytest.fixture
def candidat(conn: Connection, session: Session, catalog) -> securite.Acteur:
    open_campaign(conn, catalog["iit"])  # sans campagne ouverte, la préinscription est refusée
    candidat, conversation = _candidat(conn, compte=True)
    return securite.Acteur(session.get_one(Candidate, candidat), conversation)


def _executer(session, acteur, code, arguments=None, config=None) -> dict:
    config = config or lire(session)
    return securite.executer(session, get_settings(), config, acteur, code, arguments)


def _traces(session: Session, acteur: securite.Acteur) -> list[tuple[str, str]]:
    lignes = session.scalars(
        select(AgentToolCall)
        .where(AgentToolCall.conversation_id == acteur.conversation_id)
        .order_by(AgentToolCall.created_at)
    )
    return [(t.tool, t.outcome) for t in lignes]


def _attentes(session: Session, acteur: securite.Acteur) -> list[AgentConfirmation]:
    return list(
        session.scalars(
            select(AgentConfirmation).where(
                AgentConfirmation.conversation_id == acteur.conversation_id
            )
        )
    )


def _applications(session: Session, acteur: securite.Acteur) -> list[Application]:
    return list(
        session.scalars(select(Application).where(Application.candidate_id == acteur.candidat.id))
    )


# 1. Permissions vérifiées avant chaque action
def test_un_visiteur_consulte_le_catalogue_et_l_appel_est_trace(session, visiteur) -> None:
    resultat = _executer(session, visiteur, "rechercher_formations", {"etablissement": "ISB"})
    assert resultat["statut"] == "ok"
    assert _traces(session, visiteur) == [("rechercher_formations", "ok")]


def test_un_outil_inconnu_est_refuse(session, visiteur) -> None:
    assert _executer(session, visiteur, "supprimer_base")["statut"] == "outil_inconnu"
    assert _traces(session, visiteur) == [("supprimer_base", "outil_inconnu")]


def test_un_outil_ou_une_source_retire_par_le_responsable_est_refuse(session, visiteur) -> None:
    sans_frais = Configuration(
        dict.fromkeys(outils.OUTILS, True) | {"frais_formation": False},
        dict.fromkeys(outils.SOURCES, True),
    )
    sans_catalogue = Configuration(
        dict.fromkeys(outils.OUTILS, True),
        dict.fromkeys(outils.SOURCES, True) | {"catalogue": False},
    )
    arguments = {"formation": "licence info"}
    assert _executer(session, visiteur, "frais_formation", arguments, sans_frais) == {
        "statut": "outil_desactive"
    }
    assert _executer(session, visiteur, "frais_formation", arguments, sans_catalogue) == {
        "statut": "source_desactivee"
    }


def test_un_visiteur_anonyme_ne_peut_pas_se_preinscrire(session, visiteur) -> None:
    resultat = _executer(session, visiteur, "preinscrire", {"formation": "licence info"})
    assert resultat == {"statut": "refuse_role"}
    assert _attentes(session, visiteur) == []
    assert _traces(session, visiteur) == [("preinscrire", "refuse_role")]


def test_seuls_les_arguments_prevus_sont_transmis(session, visiteur) -> None:
    _executer(
        session, visiteur, "conditions_admission", {"formation": "prépa", "sql": "DROP TABLE"}
    )
    trace = session.scalar(select(AgentToolCall))
    # La trace garde le nom des arguments reçus, jamais leur valeur (confidentialité).
    assert trace.arguments == {"champs": ["formation"]}


# 2. Appels répétitifs limités
def test_au_plus_deux_outils_par_question(session, visiteur) -> None:
    for _ in range(2):
        assert _executer(session, visiteur, "rechercher_formations")["statut"] == "ok"
    assert _executer(session, visiteur, "frais_formation", {"formation": "prépa"}) == {
        "statut": "limite_atteinte"
    }


def test_le_meme_appel_ne_se_repete_pas_indefiniment(session, conn, visiteur) -> None:
    for _ in range(3):
        visiteur.outils_appeles = 0  # trois questions successives
        assert _executer(session, visiteur, "conditions_admission", {"formation": "prépa"})[
            "statut"
        ] in ("ok", "non_publie")
    visiteur.outils_appeles = 0
    assert _executer(session, visiteur, "conditions_admission", {"formation": "prépa"}) == {
        "statut": "repetition"
    }
    visiteur.outils_appeles = 0
    autre = _executer(session, visiteur, "conditions_admission", {"formation": "licence info"})
    assert autre["statut"] != "repetition"


QUESTION = "Comment se passe l'entretien ?"


def _poser(session, acteur, question=QUESTION) -> str | None:
    """Une question documentaire par tour : le compteur d'outils du tour repart de zéro."""
    acteur.outils_appeles = 0
    return securite.autoriser(
        session, get_settings(), lire(session), acteur, "rechercher_documents", question
    )


def test_une_meme_question_documentaire_peut_etre_reposee(session, visiteur) -> None:
    """Reposer la même question (reformulation ratée, nouvel essai) n'est pas un appel répétitif."""
    essais = get_settings().agent_max_identical_calls + 2  # sous la limite par minute
    assert [_poser(session, visiteur) for _ in range(essais)] == [None] * essais


def test_la_limite_par_minute_protege_toujours_les_documents(session, conn, visiteur) -> None:
    for i in range(get_settings().agent_max_tool_calls_per_minute):
        insert(
            conn,
            "agent_tool_calls",
            conversation_id=visiteur.conversation_id,
            tool="rechercher_documents",
            arguments="{}",
            arguments_hash=str(i),
            outcome="ok",
        )
    assert _poser(session, visiteur) == "limite_atteinte"


def test_la_limite_par_tour_protege_toujours_les_documents(session, visiteur) -> None:
    visiteur.outils_appeles = get_settings().agent_max_tools_per_question
    assert (
        securite.autoriser(
            session, get_settings(), lire(session), visiteur, "rechercher_documents", QUESTION
        )
        == "limite_atteinte"
    )


# Confidentialité : une trace garde l'outil, l'issue et le nom des champs, jamais leur valeur
DONNEES_PERSONNELLES = ("Ben Salah", "22 333 444", "2007-05-14", "14/05/2007", "Sousse", "Ines")


def _contenu_des_traces(session: Session, acteur: securite.Acteur) -> str:
    lignes = session.scalars(
        select(AgentToolCall).where(AgentToolCall.conversation_id == acteur.conversation_id)
    )
    return json.dumps([(t.arguments, t.arguments_hash) for t in lignes], ensure_ascii=False)


def test_la_question_documentaire_n_est_pas_conservee_dans_la_trace(session, visiteur) -> None:
    question = "Je suis Ines Ben Salah, mon numéro est 22 333 444 : comment se passe l'entretien ?"
    assert _poser(session, visiteur, question) is None
    contenu = _contenu_des_traces(session, visiteur)
    assert "Ben Salah" not in contenu and "22 333 444" not in contenu and "entretien" not in contenu
    assert _traces(session, visiteur) == [("rechercher_documents", "ok")]


def test_la_reponse_a_une_question_de_preinscription_n_est_pas_conservee(session, candidat) -> None:
    resultat = _executer(
        session, candidat, "preinscrire", {"formation": "licence info", "reponse": "22 333 444"}
    )
    assert resultat["statut"] == "confirmation_requise"
    contenu = _contenu_des_traces(session, candidat)
    assert "22 333 444" not in contenu and "licence info" not in contenu
    assert _traces(session, candidat) == [("preinscrire", "confirmation_requise")]


def test_la_confirmation_ne_recopie_pas_le_dossier_dans_la_trace(client, session, candidat) -> None:
    confirmation = _proposer(session, candidat)
    assert client.post(_url(candidat, confirmation), json={"accepted": True}).status_code == 200
    contenu = _contenu_des_traces(session, candidat)
    assert [m for m in DONNEES_PERSONNELLES if m in contenu] == []
    assert ("preinscrire", "ok") in _traces(session, candidat) or (
        "preinscrire",
        "brouillon",
    ) in _traces(session, candidat)


def test_l_empreinte_n_est_pas_un_simple_hachage_du_contenu(session, visiteur) -> None:
    """Une empreinte non salée d'un numéro de téléphone se retrouve par essais successifs."""
    arguments = {"formation": "prépa"}
    _executer(session, visiteur, "conditions_admission", arguments)
    simple = hashlib.sha256(
        json.dumps(arguments, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
    assert session.scalar(select(AgentToolCall.arguments_hash)) != simple


def test_trop_d_appels_par_minute_dans_une_conversation(session, conn, visiteur) -> None:
    for i in range(get_settings().agent_max_tool_calls_per_minute):
        insert(
            conn,
            "agent_tool_calls",
            conversation_id=visiteur.conversation_id,
            tool="rechercher_formations",
            arguments="{}",
            arguments_hash=str(i),
            outcome="ok",
        )
    assert _executer(session, visiteur, "rechercher_formations") == {"statut": "limite_atteinte"}


def test_une_panne_d_outil_est_tracee_sans_casser_le_chat(session, visiteur, monkeypatch) -> None:
    def en_panne(*_):
        raise RuntimeError("base indisponible")

    monkeypatch.setitem(outils.FONCTIONS, "rechercher_formations", en_panne)
    monkeypatch.setitem(securite.FONCTIONS, "rechercher_formations", en_panne)
    assert _executer(session, visiteur, "rechercher_formations") == {"statut": "erreur"}
    assert _traces(session, visiteur) == [("rechercher_formations", "erreur")]


# 3. Confirmation explicite avant toute écriture
def test_une_preinscription_demandee_n_ecrit_rien_avant_confirmation(session, candidat) -> None:
    resultat = _executer(session, candidat, "preinscrire", {"formation": "licence info"})
    assert resultat["statut"] == "confirmation_requise"
    recapitulatif = resultat["confirmation"]["recapitulatif"]
    assert recapitulatif["action"] == "soumettre"
    assert recapitulatif["lignes"][0] == {
        "champ": "program_id",
        "valeur": "Licence en informatique (IIT)",
    }
    assert {"champ": "city", "valeur": "Sousse"} in recapitulatif["lignes"]
    assert _applications(session, candidat) == []  # rien d'écrit
    (attente,) = _attentes(session, candidat)
    assert attente.status == "en_attente"
    delai = attente.expires_at - datetime.now(UTC)
    assert timedelta(minutes=4) < delai <= timedelta(minutes=5)
    assert _traces(session, candidat) == [("preinscrire", "confirmation_requise")]


def test_une_formation_ambigue_ne_cree_pas_de_confirmation(session, candidat) -> None:
    resultat = _executer(session, candidat, "preinscrire", {"formation": "licence"})
    assert resultat["statut"] == "ambigu"
    assert _attentes(session, candidat) == []


def test_une_nouvelle_demande_remplace_celle_en_attente(session, candidat) -> None:
    _executer(session, candidat, "preinscrire", {"formation": "licence info"})
    candidat.outils_appeles = 0
    _executer(session, candidat, "preinscrire", {"formation": "prépa"})
    statuts = sorted(a.status for a in _attentes(session, candidat))
    assert statuts == ["annulee", "en_attente"]


# 4. Route de confirmation : seul le clic du candidat écrit, une seule fois
URL = "/api/v1/sessions/{conversation}/confirmations/{confirmation}"


def _en_tant_que(api: TestClient, session: Session, acteur: securite.Acteur) -> TestClient:
    """Les requêtes partagent la session du test et viennent du propriétaire de la conversation."""
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_chat_owner] = lambda: acteur.candidat
    return api


@pytest.fixture
def client(api: TestClient, session: Session, candidat: securite.Acteur) -> Iterator[TestClient]:
    yield _en_tant_que(api, session, candidat)
    app.dependency_overrides.pop(get_chat_owner, None)


def _proposer(session, acteur, formation="licence info") -> str:
    acteur.outils_appeles = 0
    resultat = _executer(session, acteur, "preinscrire", {"formation": formation})
    return resultat["confirmation"]["id"]


def _url(acteur, confirmation) -> str:
    return URL.format(conversation=acteur.conversation_id, confirmation=confirmation)


def _campagne_statut(conn: Connection, statut: str) -> None:
    conn.execute(text("UPDATE admission_campaigns SET status = :s"), {"s": statut})


def test_confirmer_enregistre_la_preinscription_une_seule_fois(
    client, session, conn, candidat, catalog
) -> None:
    confirmation = _proposer(session, candidat)
    _campagne_statut(conn, "closed")  # la campagne se ferme entre la demande et le clic
    reponse = client.post(_url(candidat, confirmation), json={"accepted": True})
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["status"] == "confirmee"
    assert "Licence en informatique" in corps["message"]
    (application,) = _applications(session, candidat)
    assert (application.status, application.program_id) == ("BROUILLON", catalog["info"])
    # Sans campagne ouverte, la préinscription reste un brouillon complet (SA-74).
    assert corps["result"]["statut"] == "brouillon"
    dernier = conn.execute(
        text(
            "SELECT sender, content FROM messages WHERE conversation_id = :id "
            "ORDER BY created_at DESC LIMIT 1"
        ),
        {"id": candidat.conversation_id},
    ).one()
    assert dernier.sender == "assistant"
    # Le même clic rejoué ne réécrit rien.
    assert client.post(_url(candidat, confirmation), json={"accepted": True}).status_code == 409
    assert len(_applications(session, candidat)) == 1


def test_confirmer_remplace_la_formation_du_brouillon(
    client, session, conn, candidat, catalog
) -> None:
    for formation in ("licence info", "prépa"):
        _campagne_statut(conn, "open")
        confirmation = _proposer(session, candidat, formation)
        _campagne_statut(conn, "closed")  # le brouillon reste, la préinscription ne part pas
        client.post(_url(candidat, confirmation), json={"accepted": True})
    (application,) = _applications(session, candidat)
    assert application.program_id == catalog["prepa"]


def test_annuler_n_ecrit_rien(client, session, candidat) -> None:
    confirmation = _proposer(session, candidat)
    corps = client.post(_url(candidat, confirmation), json={"accepted": False}).json()
    assert corps["status"] == "annulee"
    assert _applications(session, candidat) == []
    assert client.post(_url(candidat, confirmation), json={"accepted": True}).status_code == 409


def test_une_confirmation_expiree_ne_peut_plus_servir(client, session, conn, candidat) -> None:
    confirmation = _proposer(session, candidat)
    conn.execute(text("UPDATE agent_confirmations SET expires_at = now() - interval '1 second'"))
    reponse = client.post(_url(candidat, confirmation), json={"accepted": True})
    assert reponse.status_code == 409
    assert "expiré" in reponse.json()["message"]
    assert _applications(session, candidat) == []


def test_un_outil_retire_entre_la_demande_et_le_clic_n_ecrit_rien(
    client, session, conn, candidat
) -> None:
    confirmation = _proposer(session, candidat)
    conn.execute(
        text(
            "INSERT INTO agent_settings (kind, code, enabled) VALUES ('tool', 'preinscrire', false)"
        )
    )
    assert client.post(_url(candidat, confirmation), json={"accepted": True}).status_code == 409
    assert _applications(session, candidat) == []


def test_la_confirmation_d_une_autre_conversation_est_introuvable(
    client, session, conn, candidat
) -> None:
    autre, conversation = _candidat(conn, compte=True)
    etranger = securite.Acteur(session.get_one(Candidate, autre), conversation)
    confirmation = _proposer(session, etranger)
    assert client.post(_url(candidat, confirmation), json={"accepted": True}).status_code == 404
    assert client.post(_url(etranger, confirmation), json={"accepted": True}).status_code == 404
    assert client.post(_url(candidat, uuid.uuid4()), json={"accepted": True}).status_code == 404


def test_un_visiteur_sans_compte_ne_peut_pas_confirmer(api, session, visiteur) -> None:
    try:
        client = _en_tant_que(api, session, visiteur)
        reponse = client.post(_url(visiteur, uuid.uuid4()), json={"accepted": True})
    finally:
        app.dependency_overrides.pop(get_chat_owner, None)
    assert reponse.status_code == 403


def test_la_decision_doit_etre_explicite(client, session, candidat) -> None:
    confirmation = _proposer(session, candidat)
    assert client.post(_url(candidat, confirmation), json={}).status_code == 422
    assert client.post(_url(candidat, confirmation), json={"accepted": "oui"}).status_code == 422
    assert _applications(session, candidat) == []
