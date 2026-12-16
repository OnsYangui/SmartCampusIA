"""SA-66 — Orientation personnalisée : profil demandé, comparé aux prérequis, avis expliqué."""

import hashlib
import uuid
from collections.abc import Iterator
from datetime import date, timedelta

import pytest
from sqlalchemy import Connection, text
from sqlalchemy.orm import Session

from app.agent import orientation, securite
from app.agent.configuration import lire
from app.core.config import get_settings
from app.models import Candidate, Conversation
from tests.factories import insert


@pytest.fixture
def session(conn: Connection) -> Iterator[Session]:
    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
        yield session


def _publier(conn: Connection, programme: uuid.UUID, **conditions) -> None:
    valeurs = {
        "id": programme,
        "debut": date.today() - timedelta(days=30),
        "sections": conditions.get("sections"),
        "moyenne": conditions.get("moyenne"),
        "prerequis": conditions.get("prerequis"),
    }
    conn.execute(
        text(
            "UPDATE programs SET admission_source_url = 'https://iit.example/admission', "
            "admission_verified_on = '2026-09-01', admission_status = 'published', "
            "admission_valid_from = :debut, admission_bac_sections = :sections, "
            "min_bac_average = :moyenne, prerequisites = :prerequis WHERE id = :id"
        ),
        valeurs,
    )


@pytest.fixture
def offre(conn: Connection, catalog) -> dict[str, uuid.UUID]:
    """Le catalogue de test avec des conditions publiées, comme sur iit.tn."""
    conn.execute(
        text("UPDATE programs SET field = 'Génie informatique' WHERE id = :id"),
        {"id": catalog["genie"]},
    )
    _publier(conn, catalog["prepa"], sections=["Mathématiques", "Sciences techniques"])
    _publier(conn, catalog["info"], sections=["Mathématiques", "Informatique"], moyenne=12)
    _publier(
        conn,
        catalog["genie"],
        prerequis="Cycle préparatoire (MP, PC, PT) ou licence en informatique.",
    )
    return catalog


def _profil(**valeurs) -> dict:
    base = {
        "diplome": "bac maths",
        "niveau": "bac obtenu",
        "domaine": "informatique",
        "objectifs": "devenir ingénieur",
        "moyenne": "14",
    }
    return {k: v for k, v in (base | valeurs).items() if v is not None}


def _codes(resultat: dict) -> list[str]:
    return [r["code"] for r in resultat["recommandations"]]


# 1. Les informations demandées et leur lecture
@pytest.mark.parametrize(
    ("diplome", "section"),
    [
        ("bac maths", "Mathématiques"),
        ("Bac Sciences exp", "Sciences expérimentales"),
        ("bac info", "Sciences de l'informatique"),
        ("bac technique", "Sciences techniques"),
        ("baccalauréat économie et gestion", "Économie et gestion"),
        ("باك رياضيات", "Mathématiques"),
        ("cycle préparatoire", None),
    ],
)
def test_la_section_du_bac_est_reconnue(diplome, section) -> None:
    assert orientation.section_bac(diplome) == section


@pytest.mark.parametrize(
    ("texte", "niveau"),
    [
        ("je suis en terminale", "bac"),
        ("bac obtenu", "bac"),
        ("2e année prépa", "bac+2"),
        ("BTS", "bac+2"),
        ("licence en informatique", "bac+3"),
        ("bac + 5", "bac+5"),
        ("", None),
        ("je ne sais pas", None),
    ],
)
def test_le_niveau_est_reconnu(texte, niveau) -> None:
    assert orientation.niveau_de(texte) == niveau


@pytest.mark.parametrize("langue", ["fr", "en", "ar", "derja", "arabizi"])
def test_chaque_question_existe_dans_la_langue_du_candidat(langue) -> None:
    for champ in orientation.CHAMPS:
        assert orientation.question(champ, langue)
    assert "baccalauréat" in orientation.question("diplome", "fr")  # puces de sections (SA-87)


# 2. Une question à la fois tant que le profil est incomplet
def test_le_profil_se_complete_au_fil_de_la_conversation(session, conn) -> None:
    candidat = insert(conn, "candidates", session_id_hash=hashlib.sha256(b"o").hexdigest())
    conversation = insert(conn, "conversations", candidate_id=candidat)
    profil = orientation.fusionner(session, conversation, {"domaine": "informatique"})
    assert orientation.manquant(profil) == "diplome"
    profil = orientation.fusionner(session, conversation, {"diplome": "bac maths"})
    assert profil["niveau"] == "bac"  # déduit du diplôme : pas de question inutile
    assert orientation.manquant(profil) == "objectifs"
    profil = orientation.fusionner(session, conversation, {"objectifs": "ingénieur"})
    assert orientation.manquant(profil) is None
    assert session.get_one(Conversation, conversation).orientation_profile == profil


def test_le_niveau_du_diplome_l_emporte_sur_un_niveau_devine(session, conn) -> None:
    candidat = insert(conn, "candidates", session_id_hash=hashlib.sha256(b"n").hexdigest())
    conversation = insert(conn, "conversations", candidate_id=candidat)
    profil = orientation.fusionner(
        session, conversation, {"diplome": "bac maths", "niveau": "licence"}
    )
    assert profil["niveau"] == "bac"  # un bachelier ne se voit pas proposer le cycle ingénieur


def test_un_profil_incomplet_donne_la_question_suivante(session, offre) -> None:
    resultat = orientation.orienter(session, _profil(objectifs=None, niveau=None, diplome=None))
    assert resultat["statut"] == "profil_incomplet"
    assert resultat["manquant"] == "diplome"


# 3. Comparaison aux prérequis publiés et recommandations expliquées
def test_un_bachelier_en_maths_qui_vise_ingenieur(session, offre) -> None:
    resultat = orientation.orienter(session, _profil())
    assert resultat["statut"] == "ok"
    assert _codes(resultat) == ["IIT-PREPA", "IIT-LIC-INFO"]  # la prépa sert mieux l'objectif
    prepa, licence = resultat["recommandations"]
    assert "Votre bac Mathématiques fait partie des sections acceptées." in prepa["raisons"]
    assert any("Ingénieur en génie logiciel" in r for r in prepa["raisons"])  # passerelle
    assert any("cycle ingénieur" in r for r in prepa["raisons"])
    assert "Votre moyenne (14) atteint le minimum publié (12.00)." in licence["raisons"]
    assert licence["source"] == "https://iit.example/admission"
    assert resultat["ecartees"] == []
    assert "décision" in resultat["avertissement"]


def test_une_section_non_acceptee_ecarte_la_formation_avec_son_motif(session, offre) -> None:
    resultat = orientation.orienter(session, _profil(diplome="bac lettres", moyenne=None))
    assert _codes(resultat) == []
    motifs = {e["code"]: e["motif"] for e in resultat["ecartees"]}
    assert motifs["IIT-LIC-INFO"] == "La section Lettres n'est pas dans les sections publiées."


def test_une_moyenne_insuffisante_ecarte_la_formation(session, offre) -> None:
    resultat = orientation.orienter(session, _profil(moyenne="10,5"))
    assert "IIT-LIC-INFO" not in _codes(resultat)
    (ecartee,) = resultat["ecartees"]
    assert ecartee["motif"] == "La moyenne minimale publiée est 12.00."


def test_sans_moyenne_le_minimum_est_signale_a_verifier(session, offre) -> None:
    resultat = orientation.orienter(session, _profil(moyenne=None))
    licence = next(r for r in resultat["recommandations"] if r["code"] == "IIT-LIC-INFO")
    assert "Moyenne minimale publiée : 12.00." in licence["a_verifier"]


def test_un_licencie_en_informatique_est_oriente_vers_le_cycle_ingenieur(session, offre) -> None:
    profil = _profil(diplome="licence en informatique", niveau="licence", moyenne=None)
    resultat = orientation.orienter(session, profil)
    assert _codes(resultat) == ["IIT-ING-GL"]
    (genie,) = resultat["recommandations"]
    assert "Votre diplôme figure dans les prérequis publiés." in genie["raisons"]
    assert "Elle mène au diplôme d'ingénieur, en accord avec votre objectif." in genie["raisons"]


def test_des_conditions_non_publiees_restent_a_verifier(session, catalog) -> None:
    resultat = orientation.orienter(
        session, _profil(diplome="bac eco", domaine="gestion", objectifs="travailler vite")
    )
    (gestion,) = resultat["recommandations"]
    assert gestion["code"] == "ISB-LIC-GEST"
    assert gestion["a_verifier"] == ["Les conditions d'admission ne sont pas encore publiées."]
    assert "Elle mène à une licence en 3 ans, en accord avec votre objectif." in gestion["raisons"]


def test_aucune_formation_dans_le_domaine(session, offre) -> None:
    resultat = orientation.orienter(session, _profil(domaine="médecine"))
    assert resultat["recommandations"] == [] and resultat["ecartees"] == []


# 4. Par l'agent : le Backend garde le profil entre les questions
def test_l_agent_demande_une_information_a_la_fois(session, conn, offre) -> None:
    candidat = insert(conn, "candidates", session_id_hash=hashlib.sha256(b"a").hexdigest())
    conversation = insert(conn, "conversations", candidate_id=candidat)
    acteur = securite.Acteur(session.get_one(Candidate, candidat), conversation)

    def dire(**arguments) -> dict:
        acteur.outils_appeles = 0
        return securite.executer(
            session, get_settings(), lire(session), acteur, "orienter_candidat", arguments
        )

    assert dire(domaine="informatique")["manquant"] == "diplome"
    assert dire(diplome="bac maths", moyenne=14)["manquant"] == "objectifs"
    resultat = dire(objectifs="devenir ingénieur")
    assert resultat["statut"] == "ok"
    assert _codes(resultat) == ["IIT-PREPA", "IIT-LIC-INFO"]
