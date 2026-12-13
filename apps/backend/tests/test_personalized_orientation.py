"""SA-66 tests using existing chat paths and controlled catalogue data."""

from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.agents import configuration, registry
from app.agents.orientation_profile import extract_profile
from app.agents.policy import ToolPermissionDenied, ToolRateLimited
from app.schemas.agent_config import AgentState
from app.schemas.chat import ChatTurn
from app.services import catalog
from app.services.retrieval import Passage
from tests.test_agent_tools import answer, client, streamed, stub_pipeline, visitor_actor

FIELDS = {
    "Diplôme": "Baccalauréat obtenu",
    "Niveau": "Terminale validée",
    "Domaine": "Informatique",
    "Objectif": "Développeur logiciel",
}
START = "Je souhaite une orientation personnalisée."


def message(*, without=None, extra=""):
    return "\n".join(
        [START, *(f"{name} : {value}" for name, value in FIELDS.items() if name != without), extra]
    )


@pytest.fixture(scope="session")
def migrated_database():
    """Use a catalogue double with no local PostgreSQL migration."""


@pytest.fixture
def orientation(monkeypatch):
    monkeypatch.setattr(configuration, "read_configuration", lambda _: AgentState())
    now = date.today()
    db = Mock()
    institution = SimpleNamespace(
        id=uuid4(), code="IIT", name="Institut International de Technologie"
    )
    program = SimpleNamespace(
        id=uuid4(),
        code="IIT-LIC-INFO",
        name="Licence en informatique",
        institution=institution,
        field="Informatique",
        type="licence",
        duration_years=3,
        description="Programmation et systèmes.",
        career_outcomes="Développeur logiciel.",
        valid_from=now - timedelta(days=10),
        valid_until=now + timedelta(days=10),
        admission_is_demo=False,
    )
    requirements = catalog.Requirements(
        ["Mathématiques"],
        Decimal("12"),
        None,
        "https://iit.tn/admissions",
        now,
        now - timedelta(days=5),
        now + timedelta(days=5),
    )
    listing = Mock(return_value=([program], 1))
    admissions = Mock(return_value=requirements)
    audit = Mock()
    monkeypatch.setattr(catalog, "list_programs", listing)
    monkeypatch.setattr(catalog, "published_requirements", admissions)
    monkeypatch.setattr(registry, "ActionLog", audit)
    return SimpleNamespace(
        db=db,
        program=program,
        requirements=requirements,
        listing=listing,
        admissions=admissions,
        audit=audit,
    )


@pytest.mark.parametrize(
    ("missing", "prompt"),
    [
        ("Diplôme", "Quel diplôme"),
        ("Niveau", "Quel est ton niveau"),
        ("Domaine", "Dans quel domaine"),
        ("Objectif", "Quel est ton objectif"),
    ],
)
def test_incomplete_profiles_ask_one_targeted_question_without_a_lookup(
    orientation, missing, prompt
):
    result = answer(orientation.db, message(without=missing))
    assert result.status == "clarification"
    assert result.message.startswith(prompt) and result.message.count("?") == 1
    assert len(result.message.partition("?")[2].strip()) > 15
    orientation.listing.assert_not_called()
    orientation.audit.assert_not_called()


def test_starting_orientation_without_any_profile_asks_for_diploma(orientation):
    result = answer(orientation.db, "Peux-tu m’aider à choisir une formation ?")
    assert result.status == "clarification"
    assert result.message.startswith("Quel diplôme")


def test_profile_can_be_completed_across_existing_chat_turns(orientation):
    history = [ChatTurn(role="user", content=message(without="Objectif"))]
    initial = answer(orientation.db, history[0].content)
    history.append(ChatTurn(role="assistant", content=initial.message))
    result = answer(orientation.db, "Développeur logiciel", history)
    assert result.status == "answered" and "Licence en informatique" in result.message
    orientation.listing.assert_called_once()


def test_four_questions_collect_one_value_at_a_time(orientation):
    history = []
    question = START
    for field, value in FIELDS.items():
        result = answer(orientation.db, question, history)
        assert result.status == "clarification", field
        history.extend(
            [
                ChatTurn(role="user", content=question),
                ChatTurn(role="assistant", content=result.message),
            ]
        )
        question = value
    final = answer(orientation.db, question, history)
    assert final.status == "answered"
    orientation.audit.return_value.reserve.assert_called_once()


def test_pasted_wizard_prefill_reuses_profile_but_does_not_trust_its_verdict(orientation):
    wizard = (
        "Bonjour, j’ai utilisé l’outil d’orientation. Voici mon profil :\n"
        "- Niveau : Terminale\n- Bac : section Mathématiques, moyenne 9/20\n"
        "- Intérêts : Informatique\n- Diplôme : Bac obtenu\n"
        "- Établissement souhaité : IIT\n"
        "- Licence en informatique (IIT) : admissible\nObjectif : Développeur logiciel"
    )
    result = answer(orientation.db, wizard)
    assert "Non compatible selon les informations publiées" in result.message
    assert orientation.listing.call_args.args[1].institution == "IIT"


def test_inconsistent_diploma_and_level_ask_for_correction(orientation):
    question = (
        message()
        .replace("Baccalauréat obtenu", "Bac en cours")
        .replace("Terminale validée", "bac+3 validé")
    )
    result = answer(orientation.db, question)
    assert result.status == "clarification" and "post-bac" in result.message
    orientation.listing.assert_not_called()


def test_candidate_statement_can_correct_an_earlier_value():
    profile = extract_profile(
        "Niveau : Bac+3 validé",
        [ChatTurn(role="user", content=message())],
    )
    assert profile.level == "Bac+3 validé"
    assert profile.diploma == "Baccalauréat obtenu"


def test_hypothetical_or_uncertain_details_are_not_confirmed():
    profile = extract_profile(
        "Si j’ai obtenu une licence, quelles options ?\nDomaine : peut-être informatique", []
    )
    assert profile.diploma is None and profile.domain is None


def test_unknown_value_does_not_repeat_the_same_prompt(orientation):
    first = answer(orientation.db, message(without="Domaine"))
    history = (
        ChatTurn(role="user", content=message(without="Domaine")),
        ChatTurn(role="assistant", content=first.message),
    )
    result = answer(orientation.db, "Je ne sais pas", history)
    assert result.status == "no_evidence" and result.message != first.message
    orientation.listing.assert_not_called()


@pytest.mark.parametrize(
    ("average", "status"),
    [
        ("12/20", "Compatible selon les informations disponibles"),
        ("11,5/20", "Non compatible selon les informations publiées"),
        ("non précisée", "Compatibilité indéterminée"),
    ],
)
def test_comparison_reports_three_states_and_never_guarantees_admission(
    orientation, average, status
):
    result = answer(
        orientation.db,
        message(extra=f"Section du bac : Mathématiques\nMoyenne du bac : {average}"),
    )
    assert status in result.message
    assert "Prérequis satisfaits" in result.message and "À vérifier" in result.message
    assert "décision finale d’admission appartient à l’établissement" in result.message
    assert "Licence en informatique" in result.message
    assert "Institut International de Technologie" in result.message
    assert any(item.source_url == "https://iit.tn/admissions" for item in result.citations)
    assert f"{orientation.requirements.valid_until:%d/%m/%Y}" in result.message


def test_published_explicit_level_is_compared_to_a_validated_level(orientation):
    orientation.admissions.return_value = catalog.Requirements(
        ["Mathématiques"],
        Decimal("12"),
        "Niveau requis : Bac+3 minimum.",
        "https://iit.tn/admissions",
        date.today(),
        date.today(),
    )
    extra = "Niveau : Bac+2 validé\nSection du bac : Mathématiques\nMoyenne du bac : 15/20"
    result = answer(orientation.db, message(extra=extra))
    assert "Non compatible selon les informations publiées" in result.message
    assert "Prérequis non satisfaits : Niveau publié : bac+3 minimum" in result.message


def test_unstructured_admission_rules_remain_unverified(orientation):
    orientation.admissions.return_value = catalog.Requirements(
        ["Mathématiques"],
        Decimal("12"),
        "Entretien et étude du dossier.",
        "https://iit.tn/admissions",
        date.today(),
        date.today(),
    )
    result = answer(orientation.db, message(extra="Bac : section Mathématiques, moyenne 15/20"))
    assert "Compatibilité indéterminée" in result.message
    assert "À vérifier : Autres prérequis publiés" in result.message


def test_multiple_candidates_have_individual_sources_and_only_one_audit_reservation(orientation):
    other = SimpleNamespace(
        **(
            vars(orientation.program)
            | {
                "id": uuid4(),
                "name": "Licence systèmes et réseaux",
                "code": "IIT-LIC-RES",
            }
        )
    )
    orientation.listing.return_value = ([orientation.program, other], 2)
    result = answer(orientation.db, message())
    assert "Licence en informatique" in result.message and other.name in result.message
    assert [citation.number for citation in result.citations] == [1, 2, 3, 4]
    orientation.audit.return_value.reserve.assert_called_once()


def test_missing_admission_keeps_the_programme_and_does_not_guarantee_compatibility(orientation):
    orientation.admissions.return_value = None
    result = answer(orientation.db, message())
    assert "Compatibilité indéterminée" in result.message
    assert "Conditions d’admission non publiées" in result.message
    assert len(result.citations) == 1 and "Licence en informatique" in result.message


def test_empty_catalogue_results_are_not_invented(orientation):
    orientation.listing.return_value = ([], 0)
    result = answer(orientation.db, message())
    assert result.status == "no_evidence"
    assert "aucune formation publiée" in result.message and not result.citations


def test_public_rag_stays_available_for_a_documentary_follow_up(orientation, monkeypatch):
    source = Passage(
        uuid4(),
        uuid4(),
        "Guide des inscriptions",
        1,
        1,
        None,
        "Apportez une copie de votre carte d’identité.",
        1,
        0.95,
        "https://iit.tn/guide/",
    )
    _, retrieve = stub_pipeline(
        monkeypatch, "Apportez une copie de votre carte d’identité [1].", [source]
    )
    history = (
        ChatTurn(role="user", content=message(without="Niveau")),
        ChatTurn(
            role="assistant", content=answer(orientation.db, message(without="Niveau")).message
        ),
    )
    result = answer(orientation.db, "Quels documents pour la Licence en informatique ?", history)
    assert result.citations[0].source_url == source.source_url
    retrieve.assert_called_once()
    orientation.listing.assert_not_called()


def test_general_greeting_does_not_start_orientation(orientation):
    assert answer(orientation.db, "Bonjour").status == "smalltalk"
    orientation.audit.assert_not_called()


def test_orientation_respects_permission_quota_and_schema(orientation):
    args = extract_profile(message(), []).model_dump(mode="json")
    with pytest.raises(ToolPermissionDenied):
        registry.TurnTools(orientation.db).execute(registry.ORIENTATION_TOOL, args)
    with pytest.raises(ValidationError):
        registry.TurnTools(orientation.db, visitor_actor()).execute(
            registry.ORIENTATION_TOOL, args | {"program_id": str(uuid4())}
        )
    orientation.audit.return_value.reserve.side_effect = ToolRateLimited
    with pytest.raises(ToolRateLimited):
        answer(orientation.db, message())
    orientation.listing.assert_not_called()


@pytest.mark.parametrize("question", [message(), message(without="Domaine")])
def test_orientation_has_the_same_result_in_json_and_sse(orientation, monkeypatch, question):
    api = client(monkeypatch, orientation.db, owner=SimpleNamespace(id=uuid4()))
    conversation = uuid4()
    json_response = api.post(
        "/chat", json={"conversation_id": str(conversation), "message": question}
    )
    stream = api.post(f"/sessions/{conversation}/messages", json={"message": question})
    assert json_response.status_code == stream.status_code == 200
    assert json_response.json() == streamed(stream)["final"]
