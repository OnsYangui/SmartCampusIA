"""Intent, institution and evidence rules found necessary by the manual test of 2026-12-07."""

import asyncio
import json
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.schemas.chat import ChatTurn
from app.services import answering
from app.services.intent import institutions_in, intent_of, search_query, wants_international
from app.services.replies import ARABIZI_LEAD, ASK_FEES
from app.services.retrieval import Passage
from tests.factories import insert


@pytest.mark.parametrize(
    ("question", "intent"),
    [
        ("Bonsoir", "greeting"),
        ("aaslema", "greeting"),
        ("3aslemaaa", "greeting"),
        ("Hello, what can you do for me?", "capability"),
        ("Salut, tu sers à quoi ?", "capability"),
        ("يعيشك برشا", "thanks"),
        ("Quelle différence entre les deux écoles ?", "comparison"),
        ("chnowa el far9 bin IIT w ISB ?", "comparison"),
        ("Quels papiers fournir pour m'inscrire ?", "documents"),
        ("شنوة الوثائق اللي لازمتني؟", "documents"),
        ("Quelles sont les conditions d'accès au mastère ?", "admission"),
        ("قداش نخلص في العام؟", "fees"),
        ("How much is the tuition?", "fees"),
        ("Quelles filières en gestion ?", "programmes"),
        ("chnouma les specialites fel electronique ?", "programmes"),
        ("Quels débouchés après le génie civil ?", "careers"),
        ("Comment joindre l'administration ?", "contact"),
        ("kifech nkallem el idara ?", "contact"),
        ("Quel est l'e-mail de la cellule d'écoute ?", "other"),  # a named service, in documents
        ("Bonjour, quelles filières en gestion ?", "programmes"),  # a greeting is not the subject
        ("L'ISB a-t-elle un club de théâtre ?", "other"),
    ],
)
def test_intent(question: str, intent: str) -> None:
    assert intent_of(question) == intent


@pytest.mark.parametrize(
    ("question", "codes"),
    [
        ("Les frais à l'IIT ?", ["IIT"]),
        ("ماذا يوجد في المعهد الدولي للتكنولوجيا؟", ["IIT"]),
        ("Tell me about the International School of Business", ["ISB"]),
        ("IIT ou ISB ?", ["IIT", "ISB"]),
        ("Et les frais ?", []),
    ],
)
def test_institutions(question: str, codes: list[str]) -> None:
    assert institutions_in(question) == codes


def test_mobility_is_only_searched_when_asked_for() -> None:
    assert not wants_international("Quels documents pour l'inscription ?")
    assert wants_international("Quels documents pour un échange à l'étranger ?")
    assert wants_international("نحب نقرا البرا")


def test_the_corpus_language_is_used_to_search_a_known_intent() -> None:
    query = search_query("شنوة الأوراق اللي يلزمني باش نسجل في الإعلامية؟", "documents")

    assert "dossier de candidature" in query and "informatique" in query


def passage(url: str, content: str, document: uuid.UUID | None = None) -> Passage:
    return Passage(uuid.uuid4(), document or uuid.uuid4(), url, 1, 1, None, content, 0.9, 0.9, url)


def test_mobility_and_career_pages_are_left_out_unless_asked() -> None:
    admission = passage("https://iit.tn/test/inscription/", "Dossier : CIN.")
    mobility = passage("https://iit.tn/international-iit/mobilite-internationale/", "Passeport.")
    careers = passage("https://iit.tn/genie-informatique/", "Métier 1 (M1) : maintenance.")

    assert answering.relevant([mobility, admission], "documents", "Quels documents ?") == [
        admission
    ]
    assert answering.relevant([mobility], "documents", "Pour un échange à l'étranger ?")
    assert answering.relevant([careers, admission], "programmes", "Quelles spécialités ?") == [
        admission
    ]
    assert answering.relevant([careers], "careers", "Quels métiers ?") == [careers]


def test_chunks_of_one_page_are_one_source() -> None:
    page = uuid.uuid4()
    first = passage("https://isb.tn/a/", "Un.", page)
    second = passage("https://isb.tn/a/", "Deux.", page)

    merged = answering.one_per_document([first, passage("https://isb.tn/b/", "Trois."), second])

    assert [p.source_url for p in merged] == ["https://isb.tn/a/", "https://isb.tn/b/"]
    assert merged[0].content == "Un.\nDeux." and merged[0].fragment_id == first.fragment_id


def test_history_reaches_the_model_only_for_a_follow_up() -> None:
    history = [
        ChatTurn(role="user", content="Quels documents pour l'inscription à l'IIT ?"),
        ChatTurn(role="assistant", content="Les diplômes [1]."),
        ChatTurn(role="user", content="Le PCP est-il gratuit à l'ISB ?"),
        ChatTurn(role="assistant", content="Oui [1]."),
    ]

    assert answering.useful_history("Quelles formations en informatique ?", history) == []
    assert answering.useful_history("Et pour les mastères ?", history) == history[-2:]


def test_the_institution_is_carried_only_when_the_question_leans_on_it() -> None:
    history = [ChatTurn(role="user", content="Parle-moi de l'IIT")]

    assert answering.institution_for("قداش تكلف القراية في المعهد؟", "fees", history) == ["IIT"]
    assert answering.institution_for("Quelles formations en droit ?", "programmes", history) == []
    assert answering.institution_for("Et à l'ISB ?", "other", history) == ["ISB"]


def test_the_reply_to_the_fee_question_stays_a_fee_question(monkeypatch) -> None:
    seen = {}

    def fake_retrieve(session, embed, question, history, intent, codes):
        if not seen:  # the first search
            seen.update(question=question, intent=intent, codes=codes)
        return []

    async def fake_reply(*_):
        return "{}"

    monkeypatch.setattr(answering, "_retrieve", fake_retrieve)
    monkeypatch.setattr(answering, "reply", fake_reply)
    monkeypatch.setattr(answering, "official_sites", lambda *_: [])
    history = [
        ChatTurn(role="user", content="C'est combien les frais ?"),
        ChatTurn(role="assistant", content=ASK_FEES["fr"]),
    ]

    asyncio.run(answering.answer(None, get_settings(), None, "IIT, génie civil", history))

    assert (seen["intent"], seen["codes"]) == ("fees", ["IIT"])
    assert seen["question"] == "C'est combien les frais ? IIT, génie civil"


@pytest.mark.parametrize(
    "question",
    [
        "Comment je fais pour m'inscrire chez vous ?",
        "n7eb nsajel, kifech na3mel ?",
        "نحب نقرا في ISB، كيفاش نعمل؟",
    ],
)
def test_asking_how_to_join_is_an_admission_question(question: str) -> None:
    assert intent_of(question) == "admission"


def run(monkeypatch, question: str, history=(), reply_text="{}", passages=()):
    seen = {}

    def fake_retrieve(session, embed, asked, history, intent, codes):
        if not seen:  # the first search
            seen.update(question=asked, intent=intent)
        return list(passages)

    async def fake_reply(*_):
        return reply_text

    monkeypatch.setattr(answering, "_retrieve", fake_retrieve)
    monkeypatch.setattr(answering, "reply", fake_reply)
    monkeypatch.setattr(answering, "official_sites", lambda *_: [])
    return asyncio.run(answering.answer(None, get_settings(), None, question, list(history))), seen


def test_a_new_question_after_the_fee_question_keeps_its_own_intent(monkeypatch) -> None:
    history = [
        ChatTurn(role="user", content="C'est combien les frais ?"),
        ChatTurn(role="assistant", content=ASK_FEES["fr"]),
    ]

    _, seen = run(monkeypatch, "Quelles filières en informatique ?", history)

    assert seen == {"question": "Quelles filières en informatique ?", "intent": "programmes"}


def grounded(text: str) -> str:
    return json.dumps({"answer": text, "citations": [1], "grounded": True})


def test_arabizi_gets_french_facts_behind_an_arabizi_line(monkeypatch) -> None:
    source = passage("https://iit.tn/gi/", "Génie informatique.")

    result, _ = run(
        monkeypatch,
        "chnouma les specialites fi informatique ?",
        reply_text=grounded("Génie informatique [1]."),
        passages=[source],
    )

    assert result.message == f"{ARABIZI_LEAD}\nGénie informatique [1]."


def test_a_list_of_documents_names_the_page_it_comes_from(monkeypatch) -> None:
    source = passage("https://iit.tn/architecture/", "Dossier : CIN.")

    general, _ = run(
        monkeypatch,
        "Quelles conditions d'admission ?",
        reply_text=grounded("La CIN [1]."),
        passages=[source],
    )
    precise, _ = run(
        monkeypatch,
        "Quelles conditions d'admission en architecture ?",
        reply_text=grounded("La CIN [1]."),
        passages=[source],
    )

    assert "« https://iit.tn/architecture/ »" in general.message  # the title of this passage
    assert "«" not in precise.message


def test_the_official_site_comes_from_the_imported_pages_when_none_is_recorded(
    conn, catalog
) -> None:
    user = insert(conn, "users", email="site@test.tn", password_hash="x", role="admin")
    insert(
        conn,
        "documents",
        institution_id=catalog["iit"],
        title="Une page",
        source_type="web_page",
        source_uri="https://iit.tn/a/page/",
        content_hash="b" * 64,
        uploaded_by=user,
        version=1,
    )
    conn.execute(text("UPDATE institutions SET website = NULL"))

    with Session(bind=conn) as session:
        sites = answering.official_sites(session, "IIT")

    assert sites == ["IIT : https://iit.tn/"]


def test_cited_sources_are_numbered_from_one(monkeypatch) -> None:
    pages = [passage(f"https://iit.tn/{n}/", f"Page {n}.") for n in "abc"]
    reply_text = json.dumps(
        {"answer": "Oui [3]. Aussi [2].", "citations": [3, 2], "grounded": True}
    )

    result, _ = run(monkeypatch, "Y a-t-il un club ?", reply_text=reply_text, passages=pages)

    assert result.message == "Oui [2]. Aussi [1]."
    assert [(c.number, c.document_title) for c in result.citations] == [
        (1, "https://iit.tn/b/"),
        (2, "https://iit.tn/c/"),
    ]
    assert [p.content for p in result.passages] == ["Page b.", "Page c.", "Page a."]


@pytest.mark.parametrize(
    "question",
    [
        "Les tarifs de la licence mécatronique ?",
        "9addeh frais mta3 cybersecurite ?",
        "قداش معاليم الأنظمة المضمنة IoT؟",
    ],
)
def test_a_fee_question_that_names_its_field_is_not_asked_back(monkeypatch, question) -> None:
    _, seen = run(monkeypatch, question)

    assert seen["intent"] == "fees"
