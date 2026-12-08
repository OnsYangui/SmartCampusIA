"""Fees and contacts quoted from published pages, with their labels and conditions."""

import pytest
from sqlalchemy import Connection
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.schemas.chat import ChatTurn
from app.services import answering, knowledge
from app.services.guards import unsupported_claims
from app.services.intent import intent_of, subject_of
from app.services.memory import MessageTooLongError, add_message, get_context
from app.services.sessions import open_session
from tests.factories import insert
from tests.test_reliability import passage

FEES = (
    "BAC Math Frais national 667DT/9 mois* Frais international 189€/9 mois* "
    "Contact Prof.Test@iit.ens.tn Objectif. "
)
NOTES = (
    "« Citation jamais fermée. Les frais indiqués ici ne comptent pas. "
    "*« Les frais indiqués ci-dessus sont donnés à titre indicatif. » "
    "*« Un droit d’inscription de 800 DT est exigé. »"
)


def publish(conn: Connection, school, user, path: str, title: str, *parts: str) -> None:
    document = insert(
        conn,
        "documents",
        institution_id=school,
        title=title,
        source_type="web_page",
        source_uri=f"https://iit.tn/{path}/",
        content_hash=f"{abs(hash(path)):064d}"[:64],
        uploaded_by=user,
        version=1,
    )
    for position, content in enumerate(parts):
        insert(
            conn,
            "document_fragments",
            document_id=document,
            institution_id=school,
            position=position,
            content=content,
            document_version=1,
            embedding=str([1.0] + [0.0] * 1023),
            is_current=True,
        )


@pytest.fixture
def site(conn: Connection, catalog: dict):
    user = insert(conn, "users", email="faits@test.tn", password_hash="x", role="admin")
    iit = catalog["iit"]
    # The conditions sit in another fragment than the amounts, as on the real pages.
    publish(conn, iit, user, "big-data", "Licence Big Data à Sfax", FEES, NOTES)
    publish(conn, iit, user, "cyber", "Licence Cybersécurité à Sfax", "Sans tarif affiché.")
    publish(conn, iit, user, "contact", "Contact", "(+216) 70 28 26 00 info@iit.tn")
    with Session(bind=conn) as session:
        yield session


def test_page_fees_keep_who_they_apply_to_and_their_conditions(site) -> None:
    message, sources = knowledge.page_fees(site, "big data", "licence", [], "fr")

    assert "Frais national : 667DT/9 mois" in message
    assert "Frais international : 189€/9 mois" in message
    assert "titre indicatif" in message and "800 DT" in message
    assert "800 DT est exigé. » [1]" in message
    assert "jamais fermée" not in message and "ne comptent pas" not in message
    assert "mensualité" in message  # the page does not say whether it is per month
    assert [s.source_url for s in sources] == ["https://iit.tn/big-data/"]


def test_no_fee_block_means_no_quoted_answer(site) -> None:
    assert knowledge.page_fees(site, "cybersécurité et réseaux", None, [], "fr") is None
    assert knowledge.page_fees(site, None, None, [], "fr") is None


def test_contacts_are_read_from_published_pages(site) -> None:
    general, sources = knowledge.contacts(site, None, ["IIT"], "fr")
    programme, _ = knowledge.contacts(site, "big data", [], "fr")

    assert "70 28 26 00" in general and "info@iit.tn" in general
    assert sources[0].source_url == "https://iit.tn/contact/"
    assert "Prof.Test@iit.ens.tn" in programme
    assert knowledge.contacts(site, None, ["ISB"], "fr") is None


@pytest.mark.parametrize("answer", ["Le coût est de 189€ par mois [1].", "189€ monthly [1]."])
def test_a_monthly_price_needs_a_source_that_says_so(answer: str) -> None:
    assert unsupported_claims(answer, "?", [passage("Frais international 189€/9 mois*")])


@pytest.mark.parametrize(
    ("text", "intent"),
    [
        ("Bonjour, comment ça va ?", "greeting"),
        ("hamdoullah", "ack"),
        ("الحمد لله", "ack"),
        ("Comment allez-vous ?", "greeting"),
    ],
)
def test_everyday_replies_do_not_reach_the_model(text: str, intent: str) -> None:
    assert intent_of(text) == intent


@pytest.mark.parametrize(
    ("question", "field"),
    [
        ("Y a-t-il des droits d'inscription ?", None),
        ("La licence en droit privé", "droit"),
        ("إجازة الأمن السيبراني", "cybersécurité et réseaux"),
        ("ليسانس بيانات ضخمة", "big data"),
    ],
)
def test_the_field_is_not_confused_with_a_look_alike(question: str, field: str | None) -> None:
    assert subject_of(question) == field


@pytest.mark.parametrize(
    ("question", "intent"),
    [("kifech ysir el 9boul ?", "admission"), ("بمن أتصل بخصوص الإجازة؟", "contact")],
)
def test_admission_and_contact_words(question: str, intent: str) -> None:
    assert intent_of(question) == intent


def test_a_registration_fee_is_a_fee_question() -> None:
    assert intent_of("فما droit d'inscription ؟") == "fees"
    assert intent_of("Y a-t-il des droits d'inscription ?") == "fees"


def test_a_long_reply_is_stored_and_the_conversation_continues(conn: Connection) -> None:
    settings = Settings()
    with Session(bind=conn) as session:
        _, visitor, conversation = open_session(session)
        add_message(session, conversation, visitor, "assistant", "a" * 5000, settings)
        turns = get_context(session, conversation, settings)["messages"]

        assert [ChatTurn.model_validate(t).role for t in turns] == ["assistant"]
        with pytest.raises(MessageTooLongError):
            add_message(session, conversation, visitor, "candidate", "a" * 5000, settings)


def test_an_off_topic_answer_is_not_only_flagged_but_withheld() -> None:
    wrong = answering.GroundedAnswer("answered", "La scolarité coûte 5800 DT [1].", language="fr")

    result = answering.consistent(wrong, "admission", "Comment se passe l'admission ?")

    assert (result.status, result.guard) == ("no_evidence", "off_topic")
    assert "5800" not in result.message and result.message == answering.NO_EVIDENCE["fr"]


def test_a_contradicted_fee_page_is_announced_as_such() -> None:
    page = "https://iit.tn/filieres-ingenieur/cycle-preparatoire/"

    assert answering.fee_notes("fr", [page]).count("\n") == 1
    assert "différent" in answering.fee_notes("fr", [page])
    assert "non vérifié" in answering.fee_notes("fr", ["https://iit.tn/autre/"])
    assert "différent" not in answering.fee_notes("fr", ["https://iit.tn/autre/"])


@pytest.mark.parametrize(
    "question",
    [
        "chnia l'email mta3 departement genie civil ?",
        "Quel est l'e-mail du département génie civil ?",
    ],
)
def test_the_address_of_a_programme_department_is_a_contact_question(question: str) -> None:
    assert intent_of(question) == "contact"


def test_phones_are_read_with_or_without_the_country_prefix() -> None:
    text = "(+216) 70 28 26 00 puis 74 248 222 et +216 70 282 610, code 2025 2026"

    assert knowledge._PHONE.findall(text) == [
        "(+216) 70 28 26 00",
        "74 248 222",
        "+216 70 282 610",
    ]


@pytest.mark.parametrize(
    ("answer", "absent"),
    [
        ("لا توجد وثيقة رسمية تذكر تكوين طهي، لكن زيارة شركة Warda تضمنت وجبات [2].", True),
        ("Aucun document officiel ne mentionne l'aviation, mais l'IIT forme des ingénieurs.", True),
        ("Les extraits fournis ne mentionnent pas la médecine. Le campus est à Sfax.", True),
        ("No official document mentions law, but a company visit took place.", True),
        ("Voici des formations. Aucune formation de pâtisserie n'est citée ici.", True),
        ("Les frais augmentent de 5 % par an ; le montant n'est pas précisé [1].", False),
        ("L'inscription ne demande aucun concours [1].", False),
    ],
)
def test_an_answer_opening_on_absence_is_recognised(answer: str, absent: bool) -> None:
    assert answering.says_absent(answer) is absent


def test_addresses_are_kept_once_in_their_longest_wording() -> None:
    page = "-Route de tunis km 10 Sfax Phone Route de tunis km 10, Technopole El Ons, Sfax"

    assert knowledge._addresses(page) == ["Route de tunis km 10, Technopole El Ons, Sfax"]


def test_a_missing_detail_is_not_a_missing_subject() -> None:
    answer = "Les documents officiels ne précisent pas le montant, mais indiquent +5 % par an."

    assert not answering.says_absent(answer)


def test_a_page_published_under_test_is_flagged_as_pending_verification() -> None:
    def answered(url: str) -> answering.GroundedAnswer:
        source = answering.Citation(1, None, None, "Bourses", 1, None, None, url)
        return answering.GroundedAnswer("answered", "Texte [1].", citations=[source])

    flagged = answering.pending_pages(answered("https://iit.tn/test/bourse/"), "fr")
    other = answering.pending_pages(answered("https://iit.tn/a-propos/"), "fr")

    assert "en attente de vérification" in flagged.message
    assert other.message == "Texte [1]."
