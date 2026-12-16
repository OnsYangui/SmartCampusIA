"""SA-76 — Préinscription et rendez-vous d'entretien menés par l'agent dans le chat.

L'agent recueille les informations une à une, présente un récapitulatif et ne fait rien avant
la confirmation explicite du candidat. Le modèle est remplacé par un routeur figé : pendant une
démarche, les réponses du candidat ne doivent même pas passer par lui.
"""

import asyncio
import hashlib
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, select, text
from sqlalchemy.orm import Session

from app.agent import demarches, rendezvous, routeur
from app.agent.routeur import Route
from app.api.visitor import get_chat_owner
from app.core.config import get_settings
from app.core.db import get_session
from app.main import app
from app.models import AgentConfirmation, Application, Appointment, Candidate, Conversation
from tests.factories import insert


@pytest.fixture
def session(conn: Connection) -> Iterator[Session]:
    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
        yield session


def _acteur(conn: Connection, session: Session, **champs) -> tuple[Candidate, uuid.UUID]:
    """Un candidat connecté, avec sa conversation ; `champs` remplit sa fiche."""
    user = insert(
        conn, "users", email=f"{uuid.uuid4()}@example.com", password_hash="x", role="candidate"
    )
    jeton = hashlib.sha256(uuid.uuid4().bytes).hexdigest()
    candidat = insert(conn, "candidates", user_id=user, session_id_hash=jeton, **champs)
    conversation = insert(conn, "conversations", candidate_id=candidat)
    return session.get_one(Candidate, candidat), conversation


@pytest.fixture
def connecte(conn, session, catalog) -> tuple[Candidate, uuid.UUID]:
    _campagne(conn, catalog["iit"])  # sans campagne ouverte, la demande est refusée d'emblée
    return _acteur(conn, session)


class Routeur:
    """Le modèle figé : il compte ses appels."""

    def __init__(self, monkeypatch, route: Route) -> None:
        self.route = route
        self.appels = 0
        monkeypatch.setattr(routeur, "choisir", self.choisir)

    async def choisir(self, *_args) -> Route:
        self.appels += 1
        return self.route


def route(outil: str, **arguments) -> Route:
    return Route(outil=outil, second_outil="aucun", **arguments)


def _dire(session, acteur, question: str) -> routeur.Tour:
    candidat, conversation = acteur
    return asyncio.run(
        routeur.repondre(session, get_settings(), None, candidat, conversation, question)
    )


def _etat(session: Session, acteur) -> dict | None:
    session.expire_all()
    return session.get_one(Conversation, acteur[1]).agent_procedure


def _applications(session: Session, acteur) -> list[Application]:
    return list(
        session.scalars(select(Application).where(Application.candidate_id == acteur[0].id))
    )


REPONSES = [
    ("Ines", "last_name"),
    ("Ben Salah", "birth_date"),
    ("14/05/2007", "phone"),
    ("22 333 444", "city"),
    ("Sousse", "bac_section"),
    ("bac maths", "bac_average"),
    ("14,5", "bac_year"),
]


def _remplir(session, acteur) -> routeur.Tour:
    _dire(session, acteur, "Inscris-moi en licence info")
    for reponse, suivant in REPONSES:
        assert _etat(session, acteur)["champ"] != suivant
        _dire(session, acteur, reponse)
        assert _etat(session, acteur)["champ"] == suivant, reponse
    return _dire(session, acteur, "2026")


# 1. Recueillir progressivement les informations
def test_l_agent_pose_une_question_a_la_fois(session, connecte, monkeypatch) -> None:
    modele = Routeur(monkeypatch, route("preinscrire", formation="licence info"))
    tour = _dire(session, connecte, "Inscris-moi en licence info")
    assert tour.outils == ["preinscrire"] and tour.confirmation is None
    assert tour.reponse.message.startswith("Quel est votre prénom ?")
    assert "étape 2 sur 9" in tour.reponse.message
    etat = _etat(session, connecte)
    assert etat["champ"] == "first_name"
    assert etat["valeurs"]["formation"] == "Licence en informatique (IIT)"
    assert _applications(session, connecte) == []  # rien n'est écrit dans le dossier
    assert modele.appels == 1


def test_les_reponses_ne_passent_pas_par_le_modele(session, connecte, monkeypatch) -> None:
    modele = Routeur(monkeypatch, route("preinscrire", formation="licence info"))
    tour = _remplir(session, connecte)
    assert modele.appels == 1  # seulement la première demande
    assert tour.confirmation is not None
    recap = tour.confirmation["recapitulatif"]
    assert recap["action"] == "soumettre"
    assert [ligne["champ"] for ligne in recap["lignes"]] == [
        "program_id",
        "first_name",
        "last_name",
        "birth_date",
        "phone",
        "city",
        "bac_section",
        "bac_average",
        "bac_year",
    ]
    assert {"champ": "birth_date", "valeur": "14/05/2007"} in recap["lignes"]
    assert {"champ": "bac_section", "valeur": "Mathématiques"} in recap["lignes"]
    assert "traitement de vos données" in tour.reponse.message
    assert _applications(session, connecte) == []


def test_une_reponse_illisible_est_redemandee(session, connecte, monkeypatch) -> None:
    Routeur(monkeypatch, route("preinscrire", formation="licence info"))
    _dire(session, connecte, "Inscris-moi en licence info")
    for reponse in ("Ines", "Ben Salah"):
        _dire(session, connecte, reponse)
    Routeur(monkeypatch, route("aucun"))
    tour = _dire(session, connecte, "demain")
    assert tour.reponse.message.startswith("Je n'ai pas compris cette réponse.")
    assert _etat(session, connecte)["champ"] == "birth_date"


def test_ce_qui_est_connu_n_est_pas_redemande(conn, session, catalog, monkeypatch) -> None:
    _campagne(conn, catalog["iit"])
    acteur = _acteur(conn, session, first_name="Ines", last_name="Ben Salah", city="Sousse")
    conn.execute(
        text("UPDATE conversations SET orientation_profile = :p WHERE id = :id"),
        {"p": '{"diplome": "bac maths", "moyenne": "15"}', "id": acteur[1]},
    )
    Routeur(monkeypatch, route("preinscrire", formation="licence info"))
    tour = _dire(session, acteur, "Inscris-moi en licence info")
    assert tour.reponse.message.startswith("Quelle est votre date de naissance")
    valeurs = _etat(session, acteur)["valeurs"]
    assert (valeurs["bac_section"], valeurs["bac_average"]) == ("Mathématiques", "15")


def test_une_autre_question_pendant_la_demarche(session, connecte, monkeypatch) -> None:
    Routeur(monkeypatch, route("preinscrire", formation="licence info"))
    _dire(session, connecte, "Inscris-moi en licence info")
    Routeur(monkeypatch, route("rechercher_formations", etablissement="ISB"))
    tour = _dire(session, connecte, "Quelles formations à l'ISB ?")
    assert tour.outils == ["rechercher_formations"]
    assert tour.reponse.message.endswith("Reprenons votre démarche : Quel est votre prénom ?")
    assert _etat(session, connecte)["champ"] == "first_name"


def test_annuler_arrete_la_demarche(session, connecte, monkeypatch) -> None:
    modele = Routeur(monkeypatch, route("preinscrire", formation="licence info"))
    _dire(session, connecte, "Inscris-moi en licence info")
    tour = _dire(session, connecte, "annuler")
    assert "Rien n'a été enregistré" in tour.reponse.message
    assert _etat(session, connecte) is None
    assert modele.appels == 1


# 2. Récapitulatif, corrections et confirmation
def test_une_correction_refait_le_recapitulatif(session, connecte, monkeypatch) -> None:
    Routeur(monkeypatch, route("preinscrire", formation="licence info"))
    premier = _remplir(session, connecte)
    tour = _dire(session, connecte, "ville : Monastir")
    assert {"champ": "city", "valeur": "Monastir"} in tour.confirmation["recapitulatif"]["lignes"]
    statuts = session.scalars(
        select(AgentConfirmation.status).where(AgentConfirmation.conversation_id == connecte[1])
    ).all()
    assert sorted(statuts) == ["annulee", "en_attente"]
    assert premier.confirmation["id"] != tour.confirmation["id"]


@pytest.fixture
def client(api: TestClient, session: Session) -> Iterator[TestClient]:
    app.dependency_overrides[get_session] = lambda: session
    yield api
    app.dependency_overrides.pop(get_chat_owner, None)


def _cliquer(client, acteur, confirmation: str, accepte: bool = True) -> dict:
    app.dependency_overrides[get_chat_owner] = lambda: acteur[0]
    url = f"/api/v1/sessions/{acteur[1]}/confirmations/{confirmation}"
    reponse = client.post(url, json={"accepted": accepte})
    assert reponse.status_code == 200, reponse.text
    return reponse.json()


def _campagne(
    conn: Connection,
    institution: uuid.UUID,
    debut: int = -30,
    fin: int = 300,
    statut: str = "open",
) -> uuid.UUID:
    """La campagne de l'établissement (une seule est ouverte à la fois) : créée, ou ses dates
    et son statut remplacés. `debut` et `fin` sont des jours à partir d'aujourd'hui."""
    aujourdhui = datetime.now(UTC).date()
    valeurs = {
        "starts_on": aujourdhui + timedelta(days=debut),
        "ends_on": aujourdhui + timedelta(days=fin),
        "status": statut,
    }
    existante = conn.execute(
        text("SELECT id FROM admission_campaigns WHERE institution_id = :i"), {"i": institution}
    ).scalar()
    if existante:
        conn.execute(
            text(
                "UPDATE admission_campaigns SET starts_on = :starts_on, ends_on = :ends_on, "
                "status = :status WHERE id = :id"
            ),
            {**valeurs, "id": existante},
        )
        return existante
    return insert(
        conn,
        "admission_campaigns",
        institution_id=institution,
        name="Admissions",
        academic_year="2026-2027",
        **valeurs,
    )


def test_confirmer_envoie_la_preinscription(
    client, conn, session, connecte, catalog, monkeypatch
) -> None:
    _campagne(conn, catalog["iit"])
    Routeur(monkeypatch, route("preinscrire", formation="licence info"))
    tour = _remplir(session, connecte)
    corps = _cliquer(client, connecte, tour.confirmation["id"])
    assert corps["status"] == "confirmee"
    assert "préinscription en « Licence en informatique (IIT) » est envoyée" in corps["message"]
    (application,) = _applications(session, connecte)
    assert (application.status, application.program_id) == ("PREINSCRIT", catalog["info"])
    candidat = session.get_one(Candidate, connecte[0].id)
    assert (candidat.first_name, candidat.city) == ("Ines", "Sousse")
    assert _etat(session, connecte) is None
    # Une nouvelle demande ne recommence pas une préinscription déjà envoyée.
    tour = _dire(session, connecte, "Inscris-moi en licence info")
    assert "déjà envoyée" in tour.reponse.message and tour.confirmation is None


def test_annuler_sur_la_carte_garde_les_reponses(client, session, connecte, monkeypatch) -> None:
    Routeur(monkeypatch, route("preinscrire", formation="licence info"))
    tour = _remplir(session, connecte)
    corps = _cliquer(client, connecte, tour.confirmation["id"], accepte=False)
    assert corps["status"] == "annulee" and "ville : Sousse" in corps["message"]
    assert _applications(session, connecte) == []
    tour = _dire(session, connecte, "téléphone : 98 765 432")
    assert {"champ": "phone", "valeur": "98 765 432"} in tour.confirmation["recapitulatif"][
        "lignes"
    ]


# 3. Rendez-vous d'entretien
@pytest.fixture
def pret(conn, session, catalog) -> tuple[Candidate, uuid.UUID]:
    """Un candidat dont l'orientation est validée, et trois créneaux libres de l'IIT."""
    acteur = _acteur(conn, session, first_name="Ines", last_name="Ben Salah")
    campagne = _campagne(conn, catalog["iit"])
    accord = insert(
        conn,
        "consents",
        candidate_id=acteur[0].id,
        text_version="v1",
        accepted_at=datetime.now(UTC),
    )
    insert(
        conn,
        "applications",
        candidate_id=acteur[0].id,
        program_id=catalog["info"],
        campaign_id=campagne,
        consent_id=accord,
        status="ORIENTATION_VALIDEE",
        submitted_at=datetime.now(UTC),
    )
    responsable = insert(
        conn,
        "users",
        email=f"{uuid.uuid4()}@example.com",
        password_hash="x",
        role="interview_manager",
        institution_id=catalog["iit"],
    )
    # Le prochain vendredi, à 9h, 10h et 14h (heure de Tunis).
    jour = datetime.now(rendezvous.HEURE_LOCALE) + timedelta(days=1)
    while jour.weekday() != 4:
        jour += timedelta(days=1)
    for heure in (9, 10, 14):
        debut = jour.replace(hour=heure, minute=0, second=0, microsecond=0)
        insert(
            conn,
            "interview_slots",
            starts_at=debut,
            ends_at=debut + timedelta(minutes=30),
            location="Salle B12",
            published_by=responsable,
            is_published=True,
        )
    return acteur


def test_l_agent_propose_les_creneaux_libres(session, pret, monkeypatch) -> None:
    Routeur(monkeypatch, route("reserver_entretien"))
    tour = _dire(session, pret, "Je veux un rendez-vous d'entretien")
    assert tour.outils == ["reserver_entretien"] and tour.confirmation is None
    lignes = tour.reponse.message.splitlines()
    assert (
        lignes[0]
        == "Voici les créneaux d'entretien libres pour « Licence en informatique (IIT) » :"
    )
    assert lignes[1].startswith("1. vendredi ") and "09:00–09:30 — Salle B12" in lignes[1]
    assert len(_etat(session, pret)["creneaux"]) == 3


def test_choisir_par_numero_puis_confirmer_reserve(client, session, pret, monkeypatch) -> None:
    modele = Routeur(monkeypatch, route("reserver_entretien"))
    _dire(session, pret, "Je veux un rendez-vous d'entretien")
    tour = _dire(session, pret, "2")
    assert modele.appels == 1
    recap = {
        ligne["champ"]: ligne["valeur"] for ligne in tour.confirmation["recapitulatif"]["lignes"]
    }
    assert recap["heure"] == "10:00 – 10:30" and recap["lieu"] == "Salle B12"
    assert session.scalars(select(Appointment)).all() == []  # rien n'est réservé
    corps = _cliquer(client, pret, tour.confirmation["id"])
    assert corps["message"].startswith("C'est réservé : votre entretien aura lieu le ")
    (rendez_vous,) = session.scalars(select(Appointment)).all()
    assert rendez_vous.status == "accepted"
    (application,) = _applications(session, pret)
    assert application.status == "ENTRETIEN_PLANIFIE"
    tour = _dire(session, pret, "Je veux un rendez-vous d'entretien")
    assert tour.reponse.message.startswith("Vous avez déjà un rendez-vous d'entretien le ")


def test_choisir_par_jour_et_heure(session, pret, monkeypatch) -> None:
    Routeur(monkeypatch, route("reserver_entretien", creneau="vendredi 14h"))
    tour = _dire(session, pret, "Je veux l'entretien vendredi à 14h")
    recap = {
        ligne["champ"]: ligne["valeur"] for ligne in tour.confirmation["recapitulatif"]["lignes"]
    }
    assert recap["heure"] == "14:00 – 14:30"


def test_changer_de_creneau_apres_la_carte(session, pret, monkeypatch) -> None:
    modele = Routeur(monkeypatch, route("reserver_entretien"))
    _dire(session, pret, "Je veux un rendez-vous d'entretien")
    _dire(session, pret, "2")
    tour = _dire(session, pret, "vendredi 14h")
    assert modele.appels == 1  # le nouveau choix ne passe pas par le modèle
    recap = {
        ligne["champ"]: ligne["valeur"] for ligne in tour.confirmation["recapitulatif"]["lignes"]
    }
    assert recap["heure"] == "14:00 – 14:30"


def test_un_creneau_pris_entre_temps_n_est_pas_reserve(
    client, conn, session, pret, monkeypatch
) -> None:
    Routeur(monkeypatch, route("reserver_entretien"))
    _dire(session, pret, "Je veux un rendez-vous d'entretien")
    tour = _dire(session, pret, "1")
    conn.execute(text("UPDATE interview_slots SET is_published = false"))
    corps = _cliquer(client, pret, tour.confirmation["id"])
    assert "n'est plus disponible" in corps["message"]
    assert session.scalars(select(Appointment)).all() == []


def test_pas_de_rendez_vous_avant_l_orientation_validee(session, connecte, monkeypatch) -> None:
    Routeur(monkeypatch, route("reserver_entretien"))
    tour = _dire(session, connecte, "Je veux un rendez-vous d'entretien")
    assert "une fois votre orientation validée" in tour.reponse.message
    assert tour.confirmation is None


# 4. Lecture des réponses
def test_lecture_des_corrections_et_de_l_annulation() -> None:
    assert demarches.correction("ville : Sousse") == ("city", "Sousse")
    assert demarches.correction("Nom de famille: Ben Salah") == ("last_name", "Ben Salah")
    assert demarches.correction("modifier le téléphone : 22 111 222") == ("phone", "22 111 222")
    assert demarches.correction("question : pourquoi ?") is None
    assert demarches.veut_annuler("Annuler") and demarches.veut_annuler("stop")
    assert not demarches.veut_annuler("Comment annuler une inscription après la rentrée ?")


def test_lecture_du_creneau_choisi() -> None:
    lundi = datetime(2026, 12, 21, 8, tzinfo=UTC)  # 9h à Tunis
    creneaux = [{"id": str(n), "debut": (lundi + timedelta(days=n)).isoformat()} for n in range(3)]
    assert rendezvous.choisir(creneaux, "2")["id"] == "1"
    assert rendezvous.choisir(creneaux, "le premier")["id"] == "0"
    assert rendezvous.choisir(creneaux, "mercredi 9h")["id"] == "2"
    assert rendezvous.choisir(creneaux, "9h") is None  # trois créneaux à 9h : ambigu
    assert rendezvous.choisir(creneaux, "7") is None
    assert rendezvous.choisir(creneaux, "c'est où ?") is None


# 4. Campagne d'admission : le contrôle avant le formulaire, et au moment de confirmer
FERMEE = "n'est pas ouverte"


@pytest.mark.parametrize(
    ("debut", "fin", "statut"),
    [(-10, -1, "open"), (1, 10, "open"), (-10, 10, "closed"), (-10, 10, "draft")],
)
def test_une_campagne_fermee_arrete_la_demande_avant_le_formulaire(
    conn, session, connecte, catalog, monkeypatch, debut, fin, statut
) -> None:
    _campagne(conn, catalog["iit"], debut, fin, statut)
    modele = Routeur(monkeypatch, route("preinscrire", formation="licence info"))
    tour = _dire(session, connecte, "Inscris-moi en licence info")
    assert tour.outils == ["preinscrire"] and tour.confirmation is None
    assert FERMEE in tour.reponse.message and "Licence en informatique" in tour.reponse.message
    assert "Quel est votre prénom" not in tour.reponse.message
    assert tour.reponse.status == "no_evidence"
    assert _etat(session, connecte) is None  # aucune démarche à reprendre
    assert _applications(session, connecte) == []
    assert session.scalars(select(AgentConfirmation)).all() == []
    assert modele.appels == 1


def test_la_campagne_de_l_etablissement_de_la_formation_est_celle_qui_compte(
    conn, session, connecte, catalog, monkeypatch
) -> None:
    """L'IIT est ouvert, l'ISB non : « licence en gestion » est une formation de l'ISB."""
    _campagne(conn, catalog["iit"], -10, 10)
    Routeur(monkeypatch, route("preinscrire", formation="licence en gestion"))
    tour = _dire(session, connecte, "Inscris-moi en licence en gestion")
    assert FERMEE in tour.reponse.message and "ISB" in tour.reponse.message
    assert tour.confirmation is None and _etat(session, connecte) is None


def test_une_campagne_qui_se_ferme_pendant_le_formulaire_arrete_la_demarche(
    conn, session, connecte, catalog, monkeypatch
) -> None:
    _campagne(conn, catalog["iit"], -10, 10)
    Routeur(monkeypatch, route("preinscrire", formation="licence info"))
    _dire(session, connecte, "Inscris-moi en licence info")
    _dire(session, connecte, "Ines")
    _campagne(conn, catalog["iit"], -10, -1)
    tour = _dire(session, connecte, "Ben Salah")
    assert FERMEE in tour.reponse.message and tour.confirmation is None
    assert _etat(session, connecte) is None and _applications(session, connecte) == []


def test_une_campagne_fermee_apres_le_recapitulatif_garde_le_brouillon_au_clic(
    client, conn, session, connecte, catalog, monkeypatch
) -> None:
    """Contrôle refait au clic : la préinscription n'est pas envoyée, le brouillon est gardé."""
    _campagne(conn, catalog["iit"], -10, 10)
    Routeur(monkeypatch, route("preinscrire", formation="licence info"))
    tour = _remplir(session, connecte)
    assert tour.confirmation is not None
    _campagne(conn, catalog["iit"], -10, -1)
    corps = _cliquer(client, connecte, tour.confirmation["id"])
    assert corps["result"]["statut"] == "brouillon"
    (application,) = _applications(session, connecte)
    assert application.status == "BROUILLON" and application.submitted_at is None
    assert application.campaign_id is None
    consentements = conn.execute(
        text("SELECT count(*) FROM consents WHERE candidate_id = :c"), {"c": connecte[0].id}
    ).scalar_one()
    assert consentements == 0  # pas d'accord enregistré pour une demande qui n'est pas partie


def test_un_visiteur_sans_compte_ne_voit_pas_la_campagne(
    conn, session, catalog, monkeypatch
) -> None:
    """Les droits passent avant : le visiteur reçoit le refus de rôle, pas l'état des campagnes."""
    _campagne(conn, catalog["iit"], -10, -1)
    visiteur = _acteur(conn, session)
    conn.execute(text("UPDATE candidates SET user_id = NULL WHERE id = :c"), {"c": visiteur[0].id})
    session.expire_all()
    Routeur(monkeypatch, route("preinscrire", formation="licence info"))
    tour = _dire(session, visiteur, "Inscris-moi en licence info")
    assert "compte candidat" in tour.reponse.message and FERMEE not in tour.reponse.message
