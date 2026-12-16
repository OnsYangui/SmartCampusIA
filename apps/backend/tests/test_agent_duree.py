# ruff: noqa: F811, E501
"""Suite de conversation : « Et combien dure cette formation ? » répond la durée de la formation.

Cas réel : après les conditions d'admission du cycle préparatoire intégré, la question suivante
envoyait le candidat vers les documents, qui listaient des formations au lieu de répondre.
La durée vient du catalogue publié ; la formation vient de la phrase ou de la conversation.
"""

import pytest

from app.agent import routeur
from app.schemas.chat import ChatTurn
from tests.test_agent_routeur import (  # noqa: F401  (fixtures)
    ENTRETIEN,
    Faux,
    _repondre,
    conditions_publiees,
    route,
    session,
    visiteur,
)

ADMISSION = "Quelles sont les conditions d'admission au cycle préparatoire intégré de l'IIT Sfax ?"
REPONSE = (
    "Conditions d'admission publiées pour « Cycle préparatoire intégré » (IIT) :\n"
    "- Sections du bac acceptées : Mathématiques [1]"
)
HISTORIQUE = (ChatTurn(role="user", content=ADMISSION), ChatTurn(role="assistant", content=REPONSE))


def test_la_question_de_suite_donne_la_duree_de_la_formation_dont_on_parlait(
    session, visiteur, monkeypatch
) -> None:
    # The router model sends the follow-up to the documents, as it did in the real conversation.
    faux = Faux(monkeypatch, route("rechercher_documents"))

    tour = _repondre(session, visiteur, "Et combien dure cette formation ?", HISTORIQUE)

    assert tour.outils == ["rechercher_formations"]
    assert "Cycle préparatoire intégré" in tour.reponse.message and "2 ans" in tour.reponse.message
    assert "Licence en informatique" not in tour.reponse.message  # not the list of programmes
    assert tour.reponse.status == "answered" and faux.questions == []  # the RAG is not called


def test_le_modele_qui_choisit_le_catalogue_sans_formation_donne_la_meme_reponse(
    session, visiteur, monkeypatch
) -> None:
    Faux(monkeypatch, route("rechercher_formations"))

    tour = _repondre(session, visiteur, "Et combien dure cette formation ?", HISTORIQUE)

    assert "2 ans" in tour.reponse.message and "Licence en informatique" not in tour.reponse.message


def test_une_formation_nommee_donne_sa_duree(session, visiteur, monkeypatch) -> None:
    Faux(monkeypatch, route("aucun"))

    tour = _repondre(session, visiteur, "Combien de temps dure le cycle préparatoire intégré ?")

    assert tour.outils == ["rechercher_formations"]
    assert "Cycle préparatoire intégré" in tour.reponse.message and "2 ans" in tour.reponse.message


@pytest.mark.parametrize(
    ("question", "attendu"),
    [("How long does this programme last?", "lasts 2 years"), ("ما هي مدة هذا التكوين؟", "سنوات")],
)
def test_la_reponse_suit_la_langue_de_la_question(
    session, visiteur, monkeypatch, question, attendu
) -> None:
    Faux(monkeypatch, route("rechercher_documents"))

    tour = _repondre(session, visiteur, question, HISTORIQUE)

    assert tour.outils == ["rechercher_formations"] and attendu in tour.reponse.message


def test_une_duree_sans_formation_connue_liste_les_durees_au_lieu_de_deviner(
    session, visiteur, monkeypatch
) -> None:
    Faux(monkeypatch, route("rechercher_documents"))

    tour = _repondre(session, visiteur, "Combien dure la formation ?")

    assert tour.outils == ["rechercher_formations"]
    assert "Cycle préparatoire intégré" in tour.reponse.message and "2 ans" in tour.reponse.message


def test_deux_formations_possibles_sont_listees_avec_leur_duree(
    session, visiteur, monkeypatch
) -> None:
    Faux(monkeypatch, route("rechercher_documents"))

    tour = _repondre(session, visiteur, "Combien dure la licence ?")

    assert tour.outils == ["rechercher_formations"]
    assert (
        "Licence en informatique" in tour.reponse.message
        and "Licence en gestion" in tour.reponse.message
    )


@pytest.mark.parametrize(
    "question",
    ["Combien dure l'entretien ?", "Combien dure le stage de la licence en informatique ?"],
)
def test_une_duree_qui_ne_concerne_pas_la_formation_reste_aux_documents(
    session, visiteur, monkeypatch, question
) -> None:
    faux = Faux(monkeypatch, route("rechercher_documents"))
    faux.reponse = ENTRETIEN

    tour = _repondre(session, visiteur, question, HISTORIQUE)

    assert tour.outils == ["rechercher_documents"] and faux.questions == [question]


def test_la_liste_des_formations_est_inchangee(session, visiteur, monkeypatch) -> None:
    Faux(monkeypatch, route("rechercher_formations", etablissement="IIT"))

    tour = _repondre(session, visiteur, "Quelles formations propose l'IIT ?")

    assert tour.outils == ["rechercher_formations"]
    assert (
        "Cycle préparatoire intégré" in tour.reponse.message
        and "Licence en informatique" in tour.reponse.message
    )


def test_une_question_mixte_garde_ses_deux_outils(session, visiteur, monkeypatch) -> None:
    Faux(
        monkeypatch, route("conditions_admission", "rechercher_documents", formation="licence info")
    )

    tour = _repondre(
        session, visiteur, "Quelle est la durée de l'entretien et le bac pour la licence info ?"
    )

    assert tour.outils == ["conditions_admission", "rechercher_documents"]


def test_le_routeur_unique_reconnait_les_questions_de_duree() -> None:
    assert routeur.veut_duree("Et combien dure cette formation ?")
    assert not routeur.veut_duree("Combien dure l'entretien ?")
