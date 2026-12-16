"""SA-65 — Les outils de consultation de l'agent ne renvoient que ce que le catalogue publie."""

import uuid
from collections.abc import Iterator
from datetime import date, timedelta

import pytest
from sqlalchemy import Connection, text
from sqlalchemy.orm import Session

from app.agent.outils import (
    FONCTIONS,
    OUTILS,
    SOURCES,
    conditions_admission,
    formation_non_publiee,
    frais_formation,
    preciser_formation,
    rechercher_formations,
    repli_documents,
    trouver_formation,
)
from tests.factories import insert


@pytest.fixture
def session(conn: Connection) -> Iterator[Session]:
    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
        yield session


def _jours(decalage: int) -> date:
    return date.today() + timedelta(days=decalage)


def _publier_conditions(conn: Connection, programme: uuid.UUID) -> None:
    conn.execute(
        text(
            "UPDATE programs SET admission_source_url = 'https://iit.example/admission', "
            "admission_verified_on = '2026-09-01', admission_status = 'published', "
            "admission_valid_from = :debut WHERE id = :id"
        ),
        {"id": programme, "debut": _jours(-30)},
    )


def _frais(conn: Connection, programme: uuid.UUID, **valeurs) -> None:
    ligne = {
        "academic_year": "2026-2027",
        "label": "Frais annuels",
        "amount": 5800,
        "status": "published",
        "valid_from": _jours(-30),
        "source_url": "https://iit.example/frais.pdf",
        "verified_on": "2026-09-01",
    }
    insert(conn, "program_fees", program_id=programme, **ligne | valeurs)


def test_chaque_outil_est_decrit_et_relie_a_une_source_connue() -> None:
    for code, outil in OUTILS.items():
        assert outil.code == code
        assert outil.description and outil.nom
        assert outil.source is None or outil.source in SOURCES
    assert set(FONCTIONS) <= set(OUTILS)
    assert not any(OUTILS[code].ecriture for code in FONCTIONS)  # SA-65 : lecture seule


def test_rechercher_formations_liste_seulement_les_formations_publiees(session, catalog) -> None:
    resultat = rechercher_formations(session, {})
    codes = {f["code"] for f in resultat["formations"]}
    assert resultat["statut"] == "ok"
    assert codes == {"IIT-PREPA", "IIT-LIC-INFO", "IIT-ING-GL", "ISB-LIC-GEST"}  # pas ISB-OLD


@pytest.mark.parametrize(
    ("arguments", "attendus"),
    [
        ({"etablissement": "ISB"}, {"ISB-LIC-GEST"}),
        ({"etablissement": "iit", "type": "prepa"}, {"IIT-PREPA"}),
        ({"type": "Ingénieur"}, {"IIT-ING-GL"}),
        ({"mot_cle": "info"}, {"IIT-LIC-INFO"}),
        ({"mot_cle": "génie logiciel"}, {"IIT-ING-GL"}),
        ({"mot_cle": "médecine"}, set()),
    ],
)
def test_rechercher_formations_applique_les_filtres(session, catalog, arguments, attendus) -> None:
    resultat = rechercher_formations(session, arguments)
    assert {f["code"] for f in resultat["formations"]} == attendus


@pytest.mark.parametrize(
    ("texte", "code"),
    [
        ("IIT-LIC-INFO", "IIT-LIC-INFO"),
        ("Licence en informatique", "IIT-LIC-INFO"),
        ("licence info", "IIT-LIC-INFO"),
        ("la prépa", "IIT-PREPA"),
        ("cycle ingénieur en génie logiciel", "IIT-ING-GL"),
        ("licence gestion à l'ISB", "ISB-LIC-GEST"),
    ],
)
def test_trouver_formation_reconnait_le_nom_donne_par_le_candidat(
    session, catalog, texte, code
) -> None:
    resolution = trouver_formation(session, texte)
    assert resolution.statut == "ok"
    assert resolution.formation.code == code


def test_une_formation_ambigue_est_signalee_avec_les_choix(session, catalog) -> None:
    resolution = trouver_formation(session, "licence")
    assert resolution.statut == "ambigu"
    assert {p.code for p in resolution.choix} == {"IIT-LIC-INFO", "ISB-LIC-GEST"}


@pytest.mark.parametrize("texte", ["médecine dentaire", "Ancienne formation", "", None])
def test_une_formation_absente_ou_retiree_est_introuvable(session, catalog, texte) -> None:
    assert trouver_formation(session, texte).statut == "introuvable"


def test_conditions_publiees_avec_leur_source(session, conn, catalog) -> None:
    _publier_conditions(conn, catalog["info"])
    resultat = conditions_admission(session, {"formation": "licence info"})
    assert resultat == {
        "statut": "ok",
        "formation": "Licence en informatique",
        "code": "IIT-LIC-INFO",
        "etablissement": "IIT",
        "sections_bac": ["Mathématiques", "Informatique"],
        "moyenne_min": "12.00",
        "prerequis": "Admission sur dossier",
        "source": "https://iit.example/admission",
        "verifie_le": "2026-09-01",
    }


def test_des_conditions_non_publiees_ne_sont_jamais_donnees(session, catalog) -> None:
    resultat = conditions_admission(session, {"formation": "IIT-LIC-INFO"})
    assert resultat == {
        "statut": "non_publie",
        "formation": "Licence en informatique",
        "code": "IIT-LIC-INFO",
    }


def test_conditions_d_une_formation_ambigue_ou_inconnue(session, catalog) -> None:
    ambigu = conditions_admission(session, {"formation": "licence"})
    assert ambigu["statut"] == "ambigu"
    assert len(ambigu["choix"]) == 2
    assert conditions_admission(session, {"formation": "médecine"}) == {
        "statut": "introuvable",
        "formation": "médecine",
    }


def test_seuls_les_tarifs_publies_et_valides_sont_donnes(session, conn, catalog) -> None:
    _frais(conn, catalog["info"])
    _frais(conn, catalog["info"], label="Brouillon", status="draft", valid_from=None)
    _frais(conn, catalog["info"], label="Expiré", valid_from=_jours(-400), valid_until=_jours(-1))
    resultat = frais_formation(session, {"formation": "licence en informatique"})
    assert resultat["statut"] == "ok"
    assert resultat["frais"] == [
        {
            "libelle": "Frais annuels",
            "annee": "2026-2027",
            "montant": "5800",
            "devise": "TND",
            "modalites": None,
            "source": "https://iit.example/frais.pdf",
        }
    ]


def test_sans_tarif_publie_l_outil_le_dit_au_lieu_d_inventer(session, catalog) -> None:
    resultat = frais_formation(session, {"formation": "Licence en gestion"})
    assert resultat == {
        "statut": "non_publie",
        "formation": "Licence en gestion",
        "code": "ISB-LIC-GEST",
    }


# SA-65 : le repli vers les documents ne s'ouvre que pour une formation que le catalogue ignore
@pytest.mark.parametrize(
    ("texte", "non_publiee"),
    [
        ("l'Ancienne formation", True),
        ("ISB-OLD", True),
        ("licence en droit", False),  # « licence » seul ne désigne pas la formation retirée
        ("master en droit des affaires", False),
        ("", False),
    ],
)
def test_une_formation_retiree_n_est_reconnue_que_si_on_la_nomme(
    session, catalog, texte, non_publiee
) -> None:
    assert formation_non_publiee(session, texte) is non_publiee


@pytest.mark.parametrize(
    ("code", "resultat", "attendu"),
    [
        ("conditions_admission", {"statut": "introuvable", "formation": "médecine"}, True),
        ("frais_formation", {"statut": "introuvable", "formation": None}, False),  # rien de nommé
        ("frais_formation", {"statut": "introuvable", "formation": "  "}, False),
        ("conditions_admission", {"statut": "non_publie", "formation": "x"}, False),
        ("conditions_admission", {"statut": "ambigu", "formation": "licence"}, False),
        ("conditions_admission", {"statut": "ok", "formation": "x"}, False),
        (
            "conditions_admission",
            {"statut": "introuvable", "formation": "Ancienne formation"},
            False,
        ),
        ("preinscrire", {"statut": "introuvable", "formation": "médecine"}, False),
        ("rechercher_formations", {"statut": "introuvable"}, False),
    ],
)
def test_le_repli_vers_les_documents_n_est_ouvert_que_pour_une_formation_inconnue(
    session, catalog, code, resultat, attendu
) -> None:
    assert repli_documents(session, code, resultat, "Question ?") is attendu


def test_l_etablissement_nomme_ferme_la_porte_aux_autres_etablissements(session, catalog) -> None:
    """« gestion » n'existe qu'à l'ISB : demandée à l'IIT, elle n'est pas trouvée ailleurs."""
    assert trouver_formation(session, "licence en gestion à l'ISB").formation.code == "ISB-LIC-GEST"
    assert trouver_formation(session, "gestion IIT").statut == "introuvable"
    assert trouver_formation(session, "licence IIT").formation.code == "IIT-LIC-INFO"


def test_une_formation_coupee_par_le_modele_est_precisee_par_la_phrase(session, catalog) -> None:
    """« licence » seul est ambigu ; l'établissement et le sujet de la phrase le départagent."""
    question = "ما هي شروط القبول في الإجازة في الإعلامية في IIT ؟"
    assert trouver_formation(session, "licence").statut == "ambigu"
    assert preciser_formation(session, "licence", "IIT", question) == "IIT-LIC-INFO"
    assert preciser_formation(session, "licence", None, "licence en gestion ?") == "ISB-LIC-GEST"
    # Toujours ambigu avec la phrase : on garde le texte du modèle, la liste des choix suit.
    assert preciser_formation(session, "licence", None, "les conditions ?") == "licence"
    # Une formation introuvable n'est jamais « rattrapée » par le reste de la phrase.
    assert preciser_formation(session, "mastère marketing", "IIT", "licence IIT ?") == (
        "mastère marketing"
    )


def test_le_repli_documents_exige_une_formation_nommee(session, catalog) -> None:
    resultat = {"statut": "introuvable", "formation": None}
    assert repli_documents(session, "frais_formation", resultat, "Et les frais ?") is False
