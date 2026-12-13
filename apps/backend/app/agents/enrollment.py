"""SA-76 — The agent guides the pre-registration and the interview booking in the chat.

No language model here: the dialogue is decided by the Backend (SA-61, hybrid architecture).

Pre-registration: the agent asks one missing field at a time. Each of its messages repeats
what is already noted (« Préinscription — déjà noté : … »), so the collected values live in the
conversation itself and survive the memory window; values already known from the account or
the SA-74 draft are taken first. The candidate may correct a value at any moment with
« Ville : Sousse ». When everything is there, the agent shows the summary and a confirmation
(TurnTools.preview): nothing is recorded before the candidate clicks « Confirmer ».

Interview: the agent lists the free slots of the candidate's ready application, numbered, the
candidate answers with a number, the agent shows the summary and the confirmation.
"""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.action_log import ConfirmationPreview
from app.agents.policy import Actor
from app.agents.registry import (
    BOOKING_TOOL,
    PREREGISTRATION_TOOL,
    SLOTS_TOOL,
    TurnTools,
)
from app.agents.tools.registration import PreregistrationArguments, SlotChoice
from app.core.security import Principal
from app.models import Application, Candidate, Institution, Profile, Program
from app.schemas.chat import ChatTurn
from app.services.applications import DRAFT
from app.services.appointments import PLANNED, READY
from app.services.catalog import offered

TUNIS = timezone(timedelta(hours=1), "Tunis")  # the institutions' time, no daylight saving

# Pre-registration fields, in the order of the form (SA-74): label, question.
FIELDS: dict[str, tuple[str, str]] = {
    "first_name": ("Prénom", "Quel est ton prénom ?"),
    "last_name": ("Nom", "Quel est ton nom de famille ?"),
    "phone": ("Téléphone", "Quel est ton numéro de téléphone ? (ex. +216 20 123 456)"),
    "birth_date": ("Date de naissance", "Quelle est ta date de naissance ? (jj/mm/aaaa)"),
    "city": ("Ville", "Dans quelle ville habites-tu ?"),
    "bac_section": (
        "Section du bac",
        "Quelle est ta section du bac ? (ex. Mathématiques, Informatique)",
    ),
    "bac_average": ("Moyenne du bac", "Quelle est ta moyenne du bac sur 20 ? (ex. 14,25)"),
    "bac_year": ("Année du bac", "En quelle année as-tu obtenu ton bac ? (ex. 2026)"),
    "program_id": (
        "Formation",
        "Quelle formation choisis-tu ? Donne son nom ou son code (ex. IIT-LIC-INFO).",
    ),
}
# Blocks of the summary card (maquette validée le 2026-12-13).
GROUPS = {
    "first_name": "Identité",
    "last_name": "Identité",
    "birth_date": "Identité",
    "phone": "Contact",
    "city": "Contact",
    "bac_section": "Baccalauréat",
    "bac_average": "Baccalauréat",
    "bac_year": "Baccalauréat",
    "program_id": "Formation",
}
NOTED = "Préinscription — déjà noté :"
SUMMARY = "Préinscription — récapitulatif :"
SLOTS = "Rendez-vous d’entretien — créneaux libres"
BOOKING = "Rendez-vous d’entretien — récapitulatif :"
_PICK = "Réponds avec le numéro du créneau qui te convient."

_PREREGISTER = re.compile(
    r"pr[ée][- ]?inscri|\bm['’ ]?inscrire\b|(ma|une) (demande|candidature)"
    r"|\bpre[- ]?regist|\bapply\b",
    re.I,
)
_WANT = re.compile(
    r"\b(je veux|je voudrais|je souhaite|j['’ ]?aimerais|commencer|faire|lancer|envoyer|"
    r"d[ée]poser|remplir|i want|i would like|start)\b",
    re.I,
)
_INTERVIEW = re.compile(r"rendez[- ]?vous|\brdv\b|entretien|cr[ée]neau|interview|appointment", re.I)
_BOOK = re.compile(
    r"r[ée]serv|prendre|choisir|fixer|planifier|disponib|libres?\b|\bbook|schedule", re.I
)
_RESUME = re.compile(r"\b(continuer|reprendre)\b", re.I)
_CANCEL = re.compile(
    r"^\s*(annule[rz]?|stop|arr[êe]te[rz]?|laisse tomber|non merci|abandonne[rz]?)\b", re.I
)
_LABELLED = re.compile(r"^[ \t]*[-•]?[ \t]*([^:\n]{2,30}?)[ \t]*:[ \t]*(\S.*?)[ \t]*$", re.M)
_CODE = re.compile(r"\(([A-Z0-9][A-Z0-9-]{1,30})\)\s*$")
_LEAD = re.compile(
    r"^(?:je m['’ ]?appelle|mon (?:pr[ée]nom|nom|num[ée]ro)(?: de famille| de t[ée]l[ée]phone)?"
    r" (?:est|c['’ ]?est)|j['’ ]?habite (?:[àa]|au|en)|je suis (?:[àa]|de|en)|c['’ ]?est|en|ma "
    r"section (?:est|c['’ ]?est)|section)\s+",
    re.I,
)
# A mark out of 20: "14,25", "14.5/20"; not a part of a longer number.
_NUMBER = re.compile(
    r"(?<!\d)(?<!\.)(?<!,)(\d{1,2}(?:[.,]\d{1,2})?)(?:\s*/\s*20)?(?!\d)(?!\.\d)(?!,\d)"
)
_SMALL_WORDS = {"des", "une", "les", "formation", "veux", "choisis", "code"}
_DAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
_MONTHS = (
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
)  # fmt: skip
_STATUSES = {
    "BROUILLON": "brouillon",
    "PREINSCRIT": "préinscrit",
    "EN_ETUDE": "en cours d’étude",
    "ORIENTATION_VALIDEE": "orientation validée",
    "ENTRETIEN_PLANIFIE": "entretien planifié",
}
SIGN_IN = (
    "Pour faire cette démarche, j’ai besoin de ton compte candidat. Connecte-toi ou crée ton "
    "compte avec le bouton ci-dessous et rattache cette conversation, puis écris-moi "
    "« {again} »."
)
CANCELLED = "D’accord, j’arrête là. Rien n’a été enregistré."


@dataclass
class Turn:
    """What the agent answers: a message and, for a summary, the confirmation to show."""

    message: str
    confirmation: ConfirmationPreview | None = None
    tool: str | None = None
    summary: list[dict[str, str]] = field(default_factory=list)  # label, value, group
    subtitle: str | None = None
    slot: dict[str, Any] | None = None  # the chosen slot, for a booking
    procedure: dict[str, Any] | None = None  # progress, or the slots to click


# ---------------------------------------------------------------- detection


def _last_assistant(history: Sequence[ChatTurn]) -> str:
    return next((t.content for t in reversed(history) if t.role == "assistant"), "")


def _flow_of(text: str) -> str | None:
    if text.startswith((NOTED, SUMMARY)):
        return "preregistration"
    if text.startswith((SLOTS, BOOKING)):
        return "interview"
    return None


def flow(question: str, history: Sequence[ChatTurn]) -> str | None:
    """Which procedure this message starts or continues, if any."""
    current = _flow_of(_last_assistant(history))
    if current and ("?" not in question or _CANCEL.search(question)):
        return current  # an answer to our own question
    if _PREREGISTER.search(question) and (
        _WANT.search(question) or len(re.findall(r"\w+", question)) <= 3
    ):
        return "preregistration"
    if _INTERVIEW.search(question) and _BOOK.search(question):
        return "interview"
    if _RESUME.search(question) and any(
        t.role == "assistant" and _flow_of(t.content) == "preregistration" for t in history
    ):
        return "preregistration"
    return None


# ---------------------------------------------------------------- parsing


def _plain(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in folded if not unicodedata.combining(c)).strip()


_LABELS = {_plain(label): name for name, (label, _) in FIELDS.items()} | {
    "tel": "phone",
    "telephone": "phone",
    "numero": "phone",
    "naissance": "birth_date",
    "date de naissance": "birth_date",
    "section": "bac_section",
    "moyenne": "bac_average",
    "annee": "bac_year",
    "nom de famille": "last_name",
}


def _text(value: str, limit: int) -> str | None:
    value = _LEAD.sub("", value.strip()).strip(" .!")
    return value[:1].upper() + value[1:] if 0 < len(value) <= limit else None


def _phone(value: str) -> str | None:
    value = re.sub(r"[\s.\-()]", " ", value).strip()
    found = re.search(r"\+?\d[\d ]{7,19}", value)
    return re.sub(r" +", " ", found.group().strip()) if found else None


def _birth_date(value: str) -> date | None:
    found = re.search(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})\b", value)
    try:
        if found:
            day, month, year = (int(part) for part in found.groups())
            parsed = date(year, month, day)
        elif iso := re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", value):
            parsed = date(*(int(part) for part in iso.groups()))
        else:
            return None
    except ValueError:
        return None
    return parsed if date(1950, 1, 1) <= parsed < date.today() else None


def _average(value: str) -> Decimal | None:
    found = _NUMBER.search(value)
    try:
        number = Decimal(found.group(1).replace(",", ".")) if found else None
    except InvalidOperation:
        return None
    return number if number is not None and 0 <= number <= 20 else None


def _year(value: str) -> int | None:
    found = re.search(r"\b(19[9]\d|20\d\d)\b", value)
    return int(found.group()) if found else None


def _programs(session: Session) -> list[tuple[Program, str]]:
    return list(
        session.execute(
            select(Program, Institution.code)
            .join(Institution, Institution.id == Program.institution_id)
            .where(offered(Program))
            .order_by(Institution.code, Program.name)
        ).all()
    )


def _program_label(program: Program) -> str:
    return f"{program.name} ({program.code})"


def find_programs(session: Session, value: str) -> list[Program]:
    """Offered programmes matching a code, or every significant word of a name."""
    wanted = _plain(value).strip(" .!")
    programs = _programs(session)
    if exact := [p for p, _ in programs if _plain(p.code) == wanted]:
        return exact
    code = _CODE.search(value.strip())
    if code and (exact := [p for p, _ in programs if p.code == code.group(1)]):
        return exact
    words = [w for w in re.findall(r"\w+", wanted) if len(w) > 2 and w not in _SMALL_WORDS]
    if not words:
        return []
    return [
        p
        for p, school in programs
        if all(w in _plain(f"{p.name} {p.code} {p.field or ''} {school}") for w in words)
    ]


# « J'ai un bac Mathématiques. » (réponse en un clic du profilage) → « Mathématiques ».
_SECTION_WORDS = re.compile(
    r"^\s*(?:(?:j['’]ai|j\s+ai)\s+(?:un|le)\s+)?(?:bac(?:calaur[ée]at)?|section)\s*(?:en|:)?\s*",
    re.IGNORECASE,
)


def _parse(session: Session, name: str, value: str) -> tuple[Any, str | None]:
    """The value of a field, or None with the reason it was not understood."""
    if name in ("first_name", "last_name", "city"):
        parsed = _text(value, 100)
        return (parsed, None) if parsed else (None, "Je n’ai pas compris.")
    if name == "bac_section":
        parsed = _text(_SECTION_WORDS.sub("", value).strip(" .!"), 50)
        return (parsed, None) if parsed else (None, "Je n’ai pas compris la section.")
    if name == "phone":
        parsed = _phone(value)
        return (parsed, None) if parsed else (None, "Ce numéro de téléphone n’est pas valide.")
    if name == "birth_date":
        parsed = _birth_date(value)
        return (parsed, None) if parsed else (None, "Cette date n’est pas valide.")
    if name == "bac_average":
        parsed = _average(value)
        return (
            (parsed, None) if parsed is not None else (None, "La moyenne doit être entre 0 et 20.")
        )
    if name == "bac_year":
        parsed = _year(value)
        return (parsed, None) if parsed else (None, "Cette année n’est pas valide.")
    found = find_programs(session, value)
    if len(found) == 1:
        return found[0], None
    if not found:
        return None, "Je ne trouve pas cette formation parmi les formations proposées."
    choices = "\n".join(f"- {_program_label(p)}" for p in found[:8])
    return None, f"Plusieurs formations correspondent :\n{choices}\nDonne son code."


def _shown(name: str, value: Any) -> str:
    if name == "birth_date":
        return value.strftime("%d/%m/%Y")
    if name == "bac_average":
        return f"{value:.2f}".replace(".", ",")
    if name == "program_id":
        return _program_label(value)
    return str(value)


def _noted(session: Session, text: str) -> dict[str, Any]:
    """Values listed in one of our own pre-registration messages."""
    values: dict[str, Any] = {}
    for label, value in _LABELLED.findall(text):
        name = _LABELS.get(_plain(label))
        if name:
            parsed, _ = _parse(session, name, value)
            if parsed is not None:
                values[name] = parsed
    return values


# ---------------------------------------------------------------- account data


def _candidate(session: Session, principal: Principal) -> Candidate | None:
    return session.scalar(select(Candidate).where(Candidate.user_id == principal.user_id))


def _known(session: Session, candidate: Candidate) -> dict[str, Any]:
    """What the account and the SA-74 draft already hold."""
    values: dict[str, Any] = {
        name: getattr(candidate, name)
        for name in ("first_name", "last_name", "phone", "birth_date", "city")
    }
    profile = session.scalar(select(Profile).where(Profile.candidate_id == candidate.id))
    for name in ("bac_section", "bac_average", "bac_year"):
        values[name] = getattr(profile, name, None)
    program_id = session.scalar(
        select(Application.program_id).where(
            Application.candidate_id == candidate.id, Application.status == DRAFT
        )
    )
    program = session.get(Program, program_id) if program_id else None
    values["program_id"] = program
    return {name: value for name, value in values.items() if value not in (None, "")}


def _applications(session: Session, candidate: Candidate) -> list[Application]:
    return list(
        session.scalars(
            select(Application)
            .where(Application.candidate_id == candidate.id)
            .order_by(Application.created_at.desc())
        )
    )


def _program_name(session: Session, application: Application) -> str:
    program = session.get(Program, application.program_id) if application.program_id else None
    return program.name if program else "formation non choisie"


# ---------------------------------------------------------------- pre-registration


def _listing(values: dict[str, Any]) -> str:
    return "\n".join(
        f"- {label} : {_shown(name, values[name])}"
        for name, (label, _) in FIELDS.items()
        if name in values
    )


def _progress(values: dict[str, Any]) -> dict[str, Any]:
    return {
        "kind": "preregistration",
        "done": [label for name, (label, _) in FIELDS.items() if name in values],
        "missing": [label for name, (label, _) in FIELDS.items() if name not in values],
    }


def preregistration(
    session: Session,
    actor: Actor,
    principal: Principal | None,
    question: str,
    history: Sequence[ChatTurn],
) -> Turn:
    if _CANCEL.search(question):
        return Turn(CANCELLED)
    candidate = _candidate(session, principal) if principal else None
    if candidate is None:
        return Turn(SIGN_IN.format(again="je veux me préinscrire"))
    sent = [a for a in _applications(session, candidate) if a.status != DRAFT]
    if sent:
        application = sent[0]
        return Turn(
            f"Ta préinscription est déjà envoyée : {_program_name(session, application)}, "
            f"statut « {_STATUSES.get(application.status, application.status.lower())} ». "
            "Pour l’entretien, écris « je veux réserver un rendez-vous »."
        )

    # Values: account and draft, then our last summary, then this message.
    values = _known(session, candidate)
    last = next(
        (t.content for t in reversed(history) if t.role == "assistant" and _flow_of(t.content)),
        "",
    )
    if _flow_of(last) == "preregistration":
        values |= _noted(session, last)
    problem = None
    labelled = {
        _LABELS[_plain(label)]: value
        for label, value in _LABELLED.findall(question)
        if _plain(label) in _LABELS
    }
    for name, value in labelled.items():
        parsed, problem = _parse(session, name, value)
        if parsed is not None:
            values[name] = parsed
    asked = next(
        (n for n, (_, prompt) in FIELDS.items() if _last_assistant(history).endswith(prompt)),
        None,
    )
    if asked and not labelled and _flow_of(_last_assistant(history)) == "preregistration":
        parsed, problem = _parse(session, asked, question)
        if parsed is not None:
            values[asked] = parsed

    missing = [name for name in FIELDS if name not in values]
    if missing:
        intro = (
            "Je t’accompagne pour ta préinscription. Je te pose quelques questions, une à la "
            "fois ; rien n’est enregistré avant ta confirmation.\n\n"
            if not _flow_of(_last_assistant(history))
            else ""
        )
        noted = f"{NOTED}\n{_listing(values)}\n\n" if values else f"{NOTED}\n- (rien encore)\n\n"
        hint = f"{problem} " if problem else ""
        return Turn(
            f"{noted}{intro}{hint}{FIELDS[missing[0]][1]}",
            procedure=_progress(values),
        )

    arguments = {
        "candidate_id": str(candidate.id),
        **{name: values[name] for name in FIELDS if name != "program_id"},
        "program_id": str(values["program_id"].id),
    }
    try:
        parsed_arguments = PreregistrationArguments.model_validate(arguments)
    except ValidationError:
        return Turn(
            f"{NOTED}\n{_listing(values)}\n\nUne information n’est pas valide. "
            "Corrige-la, par exemple « Téléphone : +216 20 123 456 »."
        )
    preview = TurnTools(session, actor_with(actor, principal)).preview(
        PREREGISTRATION_TOOL, parsed_arguments.model_dump(mode="json")
    )
    summary = [
        {"label": FIELDS[name][0], "value": _shown(name, values[name]), "group": GROUPS[name]}
        for name in FIELDS
    ]
    school = session.get(Institution, values["program_id"].institution_id)
    return Turn(
        f"{SUMMARY}\n{_listing(values)}\n\n"
        "Vérifie ces informations, puis clique sur « Confirmer » pour envoyer ta demande. "
        "En confirmant, tu acceptes le traitement de tes données pour ta candidature. "
        "Pour corriger, écris par exemple « Ville : Sousse ».",
        preview,
        PREREGISTRATION_TOOL,
        summary,
        subtitle=f"{values['program_id'].name} · {school.code}" if school else None,
        procedure=_progress(values),
    )


# ---------------------------------------------------------------- interview


def slot_label(slot: SlotChoice) -> str:
    start, end = slot.starts_at.astimezone(TUNIS), slot.ends_at.astimezone(TUNIS)
    day = f"{_DAYS[start.weekday()]} {start.day} {_MONTHS[start.month - 1]} {start.year}"
    place = f" ({slot.location})" if slot.location else ""
    return f"{day}, {start:%H:%M}–{end:%H:%M}{place}"


def slot_option(number: int, slot: SlotChoice) -> dict[str, Any]:
    start, end = slot.starts_at.astimezone(TUNIS), slot.ends_at.astimezone(TUNIS)
    day = f"{_DAYS[start.weekday()]} {start.day} {_MONTHS[start.month - 1]}"
    return {
        "number": number,
        "starts_at": slot.starts_at,
        "day": day[:1].upper() + day[1:],
        "start": f"{start:%H:%M}",
        "end": f"{end:%H:%M}",
        "location": slot.location,
    }


def _slot_lines(slots: Sequence[SlotChoice]) -> str:
    return "\n".join(f"{number}. {slot_label(slot)}" for number, slot in enumerate(slots, 1))


def interview(
    session: Session,
    actor: Actor,
    principal: Principal | None,
    question: str,
    history: Sequence[ChatTurn],
) -> Turn:
    if _CANCEL.search(question):
        return Turn(CANCELLED)
    candidate = _candidate(session, principal) if principal else None
    if candidate is None:
        return Turn(SIGN_IN.format(again="je veux réserver un rendez-vous"))
    applications = _applications(session, candidate)
    ready = next((a for a in applications if a.status == READY), None)
    if ready is None:
        if not applications or all(a.status == DRAFT for a in applications):
            return Turn(
                "Il faut d’abord envoyer ta préinscription. Écris « je veux me préinscrire » "
                "et je t’accompagne."
            )
        application = applications[0]
        if application.status == PLANNED:
            return Turn(
                f"Tu as déjà un rendez-vous d’entretien pour {_program_name(session, application)}."
            )
        return Turn(
            f"Ta demande ({_program_name(session, application)}) est au statut "
            f"« {_STATUSES.get(application.status, application.status.lower())} ». "
            "Les rendez-vous s’ouvrent une fois ton orientation validée."
        )

    writer = actor_with(actor, principal)
    arguments = {"application_id": str(ready.id)}
    slots = TurnTools(session, writer).execute(SLOTS_TOOL, arguments).slots[:8]
    programme = _program_name(session, ready)
    if not slots:
        return Turn(
            f"Il n’y a aucun créneau libre pour le moment pour {programme}. Réessaie plus tard."
        )
    listing = f"{SLOTS} pour {programme} :\n{_slot_lines(slots)}\n\n{_PICK}"
    options = {
        "kind": "interview",
        "slots": [slot_option(number, slot) for number, slot in enumerate(slots, 1)],
    }

    last = _last_assistant(history)
    if not last.startswith(SLOTS):
        return Turn(listing, procedure=options)
    number = re.search(r"\b(\d{1,2})\b", question)
    shown = dict(re.findall(r"^(\d{1,2})\. (.+)$", last, re.M))
    label = shown.get(number.group(1)) if number else None
    if label is None:
        return Turn(f"Je n’ai pas compris ton choix.\n\n{listing}", procedure=options)
    chosen = next((slot for slot in slots if slot_label(slot) == label), None)
    if chosen is None:
        return Turn(f"Ce créneau vient d’être pris.\n\n{listing}", procedure=options)
    preview = TurnTools(session, writer).preview(
        BOOKING_TOOL, {"application_id": str(ready.id), "slot_id": str(chosen.id)}
    )
    summary = [
        {"label": "Formation", "value": programme},
        {"label": "Créneau", "value": slot_label(chosen)},
    ]
    return Turn(
        f"{BOOKING}\n- Formation : {programme}\n- Créneau : {slot_label(chosen)}\n\n"
        "Clique sur « Confirmer » pour réserver ce créneau.",
        preview,
        BOOKING_TOOL,
        summary,
        subtitle=programme,
        slot=slot_option(int(number.group(1)), chosen),
    )


def actor_with(actor: Actor, principal: Principal | None) -> Actor:
    """The chat's actor, with the signed-in account that owns the conversation."""
    return Actor(actor.conversation_id, actor.visitor_id, actor.conversation_owner, principal)


def reply(
    session: Session,
    actor: Actor,
    principal: Principal | None,
    question: str,
    history: Sequence[ChatTurn],
    kind: str,
) -> Turn:
    handler = preregistration if kind == "preregistration" else interview
    return handler(session, actor, principal, question, history)


def done_message(tool: str, result: Any, programme: str | None = None) -> str:
    """The assistant's message once the candidate has confirmed."""
    if result.status != "done":
        return f"Je n’ai pas pu enregistrer : {result.message}."
    if tool == PREREGISTRATION_TOOL:
        return (
            "C’est envoyé ✅ Ta préinscription est enregistrée (statut « préinscrit »). "
            "L’établissement va l’étudier ; tu pourras réserver ton entretien une fois ton "
            "orientation validée."
        )
    slot = SlotChoice(
        id=UUID(int=0),
        starts_at=result.starts_at,
        ends_at=result.starts_at,
        location=result.location,
    )
    when = slot_label(slot).split(",")[0]
    return (
        f"C’est réservé ✅ Ton entretien est confirmé le {when} à "
        f"{result.starts_at.astimezone(TUNIS):%H:%M}"
        + (f" ({result.location})." if result.location else ".")
    )
