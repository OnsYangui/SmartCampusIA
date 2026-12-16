"""SA-62 — Les réponses écrites par le Backend à partir des outils : fidèles et sourcées."""

from app.agent.orientation import question
from app.agent.reponses import Source, langue_de, rediger

FRAIS = {
    "statut": "ok",
    "formation": "Licence en informatique",
    "etablissement": "IIT",
    "frais": [
        {
            "libelle": "Frais annuels",
            "annee": "2026-2027",
            "montant": "5800",
            "devise": "TND",
            "modalites": "en trois fois",
            "source": "https://iit.example/frais.pdf",
        }
    ],
}


def test_les_frais_sont_repris_tels_que_publies_avec_leur_source() -> None:
    partie = rediger("frais_formation", FRAIS, "fr", 5)
    assert partie.statut == "answered"
    assert "- Frais annuels 2026-2027 : 5800 TND (en trois fois)" in partie.texte
    assert partie.sources == [
        Source("Catalogue IIT — Licence en informatique", "https://iit.example/frais.pdf")
    ]


def test_la_liste_des_formations() -> None:
    resultat = {
        "statut": "ok",
        "formations": [{"nom": "Licence en gestion", "etablissement": "ISB", "duree_annees": 3}],
    }
    assert rediger("rechercher_formations", resultat, "fr", 5).texte == (
        "Formations publiées :\n- Licence en gestion (ISB, 3 ans)"
    )
    vide = rediger("rechercher_formations", {"statut": "ok", "formations": []}, "fr", 5)
    assert vide.statut == "no_evidence"


def test_une_information_non_publiee_n_est_jamais_inventee() -> None:
    partie = rediger("frais_formation", {"statut": "non_publie", "formation": "X"}, "fr", 5)
    assert partie.statut == "no_evidence" and "pas encore publiées" in partie.texte


def test_une_formation_ambigue_demande_laquelle() -> None:
    resultat = {"statut": "ambigu", "choix": [{"nom": "Licence A"}, {"nom": "Licence B"}]}
    partie = rediger("conditions_admission", resultat, "fr", 5)
    assert partie.statut == "clarification" and "Licence A, Licence B" in partie.texte


def test_un_refus_de_securite_est_explique_sans_detail_technique() -> None:
    for statut, attendu in [
        ("refuse_role", "connectez-vous"),
        ("outil_desactive", "pas disponible"),
        ("repetition", "déjà répondu"),
    ]:
        partie = rediger("preinscrire", {"statut": statut}, "fr", 5)
        assert attendu in partie.texte and partie.statut == "no_evidence"


def test_la_confirmation_donne_le_recapitulatif_et_le_delai() -> None:
    confirmation = {
        "id": "c1",
        "outil": "preinscrire",
        "recapitulatif": {
            "action": "remplacer",
            "formation": "Licence en informatique",
            "code": "IIT-LIC-INFO",
            "etablissement": "IIT",
        },
        "expire_le": "2026-12-16T10:00:00+00:00",
    }
    resultat = {"statut": "confirmation_requise", "confirmation": confirmation}
    partie = rediger("preinscrire", resultat, "fr", 5)
    assert partie.confirmation == confirmation
    assert partie.texte.startswith("Votre préinscription contient déjà une formation")
    assert "« Licence en informatique » (IIT)" in partie.texte and "5 minutes" in partie.texte


def test_la_langue_de_la_question_est_respectee() -> None:
    assert langue_de("derja") == "ar" and langue_de("arabizi") == "fr"
    assert langue_de("de") == "fr"
    anglais = rediger("frais_formation", FRAIS, "en", 5)
    assert anglais.texte.startswith("Published fees")
    profil = rediger(
        "orienter_candidat", {"statut": "profil_incomplet", "manquant": "domaine"}, "ar", 5
    )
    assert profil.texte == question("domaine", "ar")
