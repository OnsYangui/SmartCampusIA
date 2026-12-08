"""Answers built from published records, and the context and consistency rules around them."""

import asyncio
import uuid

import pytest
from sqlalchemy import Connection
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.schemas.chat import ChatTurn
from app.services import answering, knowledge
from app.services.guards import unsupported_terms
from app.services.intent import intent_of, nearest_intent, subject_of
from app.services.replies import ASK_PROGRAMME
from app.services.retrieval import Passage
from tests.factories import insert

PAGES = [
    ("iit", "filieres-ingenieur/genie-civil", "Cycle Ingénieur Génie Civil à Sfax"),
    ("iit", "filieres-ingenieur/ingenierie-genie-civil", "Génie Civil"),
    ("iit", "reseaux-et-cybersecurite", "Licence Cybersécurité à Sfax"),
    ("iit", "campus", "Campus IIT Sfax"),
    ("isb", "mmd", "Mastère Marketing Digital en Tunisie"),
    ("isb", "marketing", "Licence Marketing en Tunisie - International School of Business"),
    ("isb", "droit-prive3", "Droit privé old - International School of Business"),
]


@pytest.fixture
def pages(conn: Connection, catalog):
    user = insert(conn, "users", email="savoir@test.tn", password_hash="x", role="admin")
    for number, (school, path, title) in enumerate(PAGES):
        document = insert(
            conn,
            "documents",
            institution_id=catalog[school],
            title=title,
            source_type="web_page",
            source_uri=f"https://{school}.tn/{path}/",
            content_hash=f"{number:064d}",
            uploaded_by=user,
            version=1,
        )
        insert(
            conn,
            "document_fragments",
            document_id=document,
            institution_id=catalog[school],
            document_version=1,
            position=0,
            content=title,
            embedding=str([1.0] + [0.0] * 1023),
            is_current=True,
        )
    with Session(bind=conn) as session:
        yield session


def test_programmes_are_listed_from_published_pages_once_each(pages) -> None:
    message, sources = knowledge.programme_list(pages, "génie civil", None, [], "fr")

    assert [p.document_title for p in sources] == ["Cycle Ingénieur Génie Civil à Sfax"]
    assert "Génie Civil [1]" in message and "IIT" in message


def test_a_level_and_a_school_narrow_the_list(pages) -> None:
    _, sources = knowledge.programme_list(pages, "marketing", "mastere", ["ISB"], "fr")

    assert [p.source_url for p in sources] == ["https://isb.tn/mmd/"]


def test_obsolete_and_non_programme_pages_are_not_programmes(pages) -> None:
    titles = {p.passage.document_title for p in knowledge.programmes(pages)}

    assert "Campus IIT Sfax" not in titles and not any("old" in t for t in titles)


def test_an_unknown_field_gives_no_list(pages) -> None:
    assert knowledge.programme_list(pages, "médecine", None, [], "fr") is None


def test_admission_conditions_come_from_the_published_catalogue(conn, catalog) -> None:
    insert(
        conn,
        "programs",
        institution_id=catalog["iit"],
        code="T-PREPA",
        name="Cycle préparatoire de test",
        type="prepa",
        duration_years=2,
        prerequisites="Baccalauréat scientifique.",
        admission_source_url="https://iit.tn/prepa/",
        admission_verified_on="2026-11-14",
        admission_valid_from="2026-01-01",
        admission_status="published",
    )

    with Session(bind=conn) as session:
        message, sources = knowledge.admission(session, None, "prepa", [], "ar")
        nothing = knowledge.admission(session, "médecine", None, [], "fr")

    assert "Baccalauréat scientifique." in message and "[1]" in message
    # No website is recorded for this school and no page imported: cited, but not linked.
    assert [s.source_url for s in sources] == [None]
    assert nothing is None


@pytest.mark.parametrize(
    ("question", "intent"),
    [
        ("Coucou, ça va ?", "greeting"),
        ("Do you have a medical school?", "programmes"),
        ("نحب نعمل ماستر ماركتينغ", "programmes"),
        ("Which baccalaureate tracks are accepted?", "admission"),
        ("9addech tswa el 9raya ?", "fees"),
    ],
)
def test_more_phrasings(question: str, intent: str) -> None:
    assert intent_of(question) == intent


def passage(title: str, content: str = "Dossier.") -> Passage:
    key = uuid.uuid4()
    return Passage(key, key, title, 1, 1, None, content, 0.9, 0.9, "https://iit.tn/x/")


def test_another_programme_page_is_not_evidence_for_this_one() -> None:
    architecture = passage("École d'Architecture Privée à Sfax")
    general = passage("Inscription IIT Sfax")

    kept = answering.relevant([architecture, general], "documents", "Pièces ?", "génie civil")

    assert kept == [general]


def test_the_programme_already_discussed_is_remembered() -> None:
    history = [ChatTurn(role="user", content="Je m'intéresse au génie civil à l'IIT")]

    assert (
        answering.context_subject("Quels sont les débouchés ?", "careers", history) == "génie civil"
    )
    assert answering.context_subject("Et à l'ISB, les frais ?", "fees", history) is None
    assert answering.context_subject("Y a-t-il un club de théâtre ?", "other", history) is None


def run(monkeypatch, question: str, history=()):
    seen = {}

    def fake_retrieve(session, embed, asked, history, intent, codes):
        if not seen:  # the first search
            seen.update(asked=asked, intent=intent)
        return []

    async def fake_reply(*_):
        return "{}"

    monkeypatch.setattr(answering, "_retrieve", fake_retrieve)
    monkeypatch.setattr(answering, "reply", fake_reply)
    monkeypatch.setattr(answering, "official_sites", lambda *_: [])
    result = asyncio.run(answering.answer(None, get_settings(), None, question, list(history)))
    return result, seen


def test_documents_without_a_programme_are_asked_back_once(monkeypatch) -> None:
    first, _ = run(monkeypatch, "Quelles pièces dois-je préparer ?")
    assert (first.status, first.message) == ("clarification", ASK_PROGRAMME["fr"])

    history = [
        ChatTurn(role="user", content="Quelles pièces dois-je préparer ?"),
        ChatTurn(role="assistant", content=ASK_PROGRAMME["fr"]),
    ]
    _, seen = run(monkeypatch, "L'architecture.", history)

    assert seen["intent"] == "documents"
    assert subject_of(seen["asked"]) == "architecture"


def test_a_passport_cannot_replace_the_identity_card_it_was_an_alternative_to() -> None:
    source = [passage("Dossier", "Une copie de la pièce d’identité (CIN ou passeport).")]

    assert unsupported_terms("Un passeport.", "Quels papiers ?", source) == [
        "identity_card_dropped"
    ]
    assert unsupported_terms("La CIN ou le passeport.", "Quels papiers ?", source) == []


@pytest.mark.parametrize(
    "question",
    [
        "Quels documents apporter à l'entretien d'admission ?",
        "Which documents do I need for a scholarship?",
    ],
)
def test_documents_for_a_named_occasion_are_not_asked_back(monkeypatch, question) -> None:
    result, seen = run(monkeypatch, question)

    assert result.status != "clarification" and seen


def test_a_close_example_gives_the_intent_and_a_distant_one_does_not() -> None:
    def embed(texts: list[str]) -> list[list[float]]:
        axis = {"Combien coûtent les études ?": [1.0, 0.0], "Ça revient à cher ?": [0.9, 0.3]}
        return [axis.get(t, [0.0, 1.0] if "?" in t else [0.1, 0.1]) for t in texts]

    assert nearest_intent("Ça revient à cher ?", embed) == "fees"
    assert (
        nearest_intent("xyz", lambda texts: [[1.0, 0.0]] + [[0.0, 1.0]] * (len(texts) - 1))
        == "other"
    )


def test_a_change_of_topic_ends_what_was_remembered() -> None:
    history = [
        ChatTurn(role="user", content="Quelles formations en informatique ?"),
        ChatTurn(role="user", content="Comment contacter l'administration ?"),
    ]

    assert answering.context_subject("Quels documents fournir ?", "documents", history) is None


def test_the_field_survives_a_run_of_related_questions() -> None:
    history = [
        ChatTurn(role="user", content="Le génie civil à l'IIT m'intéresse"),
        ChatTurn(role="user", content="Quelles conditions d'admission ?"),
    ]

    assert answering.context_subject("Et les frais ?", "fees", history) == "génie civil"


def test_wanting_to_study_a_field_asks_what_is_offered() -> None:
    assert intent_of("Je voudrais étudier le génie civil, il y a quoi ?") == "programmes"


def test_a_word_inside_another_does_not_decide_the_intent() -> None:
    assert intent_of("Comment rejoindre le mastère ?") != "contact"
    assert intent_of("Comment joindre la scolarité ?") == "contact"


def test_big_data_is_a_field_that_a_follow_up_keeps() -> None:
    history = [ChatTurn(role="user", content="Parle-moi de la licence Big Data")]

    assert answering.context_subject("w 9addeh tsawem ?", "fees", history) == "big data"


def test_a_tie_or_a_numbered_question_decides_nothing() -> None:
    assert nearest_intent("xyz", lambda texts: [[1.0, 0.0]] * len(texts)) == "other"
    assert intent_of("Question numéro 2 : la bibliothèque ferme quand ?") == "other"
    assert intent_of("Quel numéro pour joindre l'école ?") == "contact"


def test_a_new_programme_question_after_ours_is_not_taken_as_the_reply(monkeypatch) -> None:
    history = [
        ChatTurn(role="user", content="Quelles pièces dois-je préparer ?"),
        ChatTurn(role="assistant", content=ASK_PROGRAMME["fr"]),
    ]

    _, seen = run(monkeypatch, "Quelles spécialités en informatique ?", history)

    assert seen["intent"] == "programmes"


def test_a_title_with_and_without_its_level_is_one_programme() -> None:
    assert knowledge._name("Licence en Management des Systèmes") == knowledge._name(
        "Management des Systèmes"
    )


def test_a_level_the_catalogue_has_no_type_for_does_not_crash(conn, catalog) -> None:
    with Session(bind=conn) as session:
        assert knowledge.admission(session, "marketing", "mastere", [], "fr") is None
