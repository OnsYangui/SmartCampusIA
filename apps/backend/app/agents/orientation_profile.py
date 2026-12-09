import re
from collections.abc import Sequence
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.catalog import ProgramType
from app.schemas.chat import ChatTurn
from app.services.guards import is_injection
from app.services.intent import institutions_in, intent_of

ProfileText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=140)]
_REQUIRED = ("diploma", "level", "domain", "goal")
_LABEL = re.compile(
    r"(?im)(?:^|[;\n])\s*[-•]?\s*(dipl[ôo]me|diploma|niveau|level|domaine|domain|"
    r"int[ée]r[êe]ts?|objectif|goal|bac|section du bac|moyenne du bac|type de formation|"
    r"[ée]tablissement souhait[ée])\s*:\s*([^\n;]+)"
)
_FIELDS = {
    "diplôme": "diploma",
    "diplome": "diploma",
    "diploma": "diploma",
    "niveau": "level",
    "level": "level",
    "domaine": "domain",
    "domain": "domain",
    "intérêt": "domain",
    "intérêts": "domain",
    "interet": "domain",
    "interets": "domain",
    "objectif": "goal",
    "goal": "goal",
    "section du bac": "bac_section",
    "moyenne du bac": "bac_average",
    "type de formation": "program_type",
    "établissement souhaité": "institution_code",
}
_EXPLICIT = {
    "diploma": r"\b(?:j['’]ai obtenu|je pr[ée]pare|i earned|i am preparing)\s+([^,.;!?\n]+)",
    "level": r"\b(?:je suis en|mon niveau est|i am in)\s+([^,.;!?\n]+)",
    "domain": (
        r"\b(?:je cherche une formation en|je m['’]int[ée]resse [àa]|interested in)"
        r"\s+([^,.;!?\n]+)"
    ),
    "goal": r"\b(?:je veux devenir|je souhaite devenir|i want to become)\s+([^,.;!?\n]+)",
}
_UNKNOWN = re.compile(
    r"^(?:non pr[ée]cis[ée]|inconnu[e]?|aucun[e]?|je ne sais pas|not specified|unknown|"
    r"pas encore connu[e]?|peut-être|probablement|je crois|je pense|si)\b",
    re.I,
)
_WIZARD = re.compile(
    r"voici mon profil|here is my profile|personali[sz]ed orientation|orientation personnalis[ée]e"
    r"|m['’]aider [àa] choisir",
    re.I,
)
_AVERAGE = re.compile(r"(?<![\d.,])([0-9]{1,2}(?:[.,][0-9]{1,2})?)\s*/\s*20(?!\d)")
_BACHELOR = re.compile(r"\b(?:baccalaur[ée]at|bac)\b(?!\s*\+)", re.I)
_PREPARING = re.compile(r"pr[ée]par|en cours|preparing", re.I)
_HIGHER = re.compile(r"\bbac\s*\+\s*[1-9]|\b(?:licence|mast[èe]re|master|doctorat)\b", re.I)
_PROMPTS = {
    "diploma": "Quel diplôme as-tu obtenu ou prépares-tu ?",
    "level": "Quel est ton niveau d’études actuel ou le dernier niveau validé ?",
    "domain": "Dans quel domaine souhaites-tu te former ?",
    "goal": "Quel est ton objectif professionnel ou académique ?",
}
_REASONS = {
    "diploma": "L’intitulé du diplôme sert à vérifier les prérequis d’entrée.",
    "level": "Le niveau aide à repérer les parcours adaptés à ton avancement.",
    "domain": "Le domaine sert à chercher les formations correspondantes dans le catalogue.",
    "goal": "Ton objectif permet d’expliquer le lien entre les formations et ton projet.",
}
_CORRECTION = (
    "Peux-tu préciser ton diplôme et ton niveau ?",
    "Le bac indiqué est en préparation, alors que le niveau déclaré est post-bac.",
)


class OrientationProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    diploma: ProfileText | None = None
    level: ProfileText | None = None
    domain: ProfileText | None = None
    goal: ProfileText | None = None
    bac_section: ProfileText | None = None
    bac_average: Annotated[Decimal, Field(ge=0, le=20, max_digits=4, decimal_places=2)] | None = (
        None
    )
    program_type: ProgramType | None = None
    institution_code: Annotated[str, StringConstraints(pattern=r"^[A-Z0-9-]{1,10}$")] | None = None

    def clarification(self) -> str | None:
        if (
            self.diploma
            and self.level
            and _BACHELOR.search(self.diploma)
            and _PREPARING.search(self.diploma)
            and _HIGHER.search(self.level)
        ):
            return " ".join(_CORRECTION)
        for field in _REQUIRED:
            if getattr(self, field) is None:
                return f"{_PROMPTS[field]} {_REASONS[field]}"
        return None


def _prompt_field(text: str) -> str | None:
    return next((field for field, prompt in _PROMPTS.items() if text.startswith(prompt)), None)


def _short_profile_reply(text: str, intent: str) -> bool:
    return intent in {"other", "unclear", "programmes"} and "?" not in text and "؟" not in text


def lacks_requested_value(question: str, history: Sequence[ChatTurn]) -> bool:
    return bool(
        history
        and history[-1].role == "assistant"
        and _prompt_field(history[-1].content)
        and _UNKNOWN.search(question.strip())
    )


def wants_orientation(question: str, intent: str, history: Sequence[ChatTurn]) -> bool:
    if intent == "orientation" or _WIZARD.search(question) or _LABEL.search(question):
        return True
    return bool(
        history
        and history[-1].role == "assistant"
        and (_prompt_field(history[-1].content) or history[-1].content.startswith(_CORRECTION[0]))
        and _short_profile_reply(question, intent)
    )


def _average(value: str) -> Decimal | None:
    match = _AVERAGE.search(value) or re.fullmatch(r"([0-9]{1,2}(?:[.,][0-9]{1,2})?)", value)
    if match:
        number = Decimal(match[1].replace(",", "."))
        if Decimal(0) <= number <= Decimal(20):
            return number
    return None


def _field_value(field: str, value: str) -> object:
    value = value.strip(" .?!؟")
    if not value or len(value) > 140 or _UNKNOWN.search(value):
        return None
    if field == "bac_average":
        return _average(value)
    if field == "program_type":
        aliases = {"master": "mastere", "mastère": "mastere", "ingénieur": "ingenieur"}
        value = aliases.get(value.casefold(), value.casefold())
        return next((item for item in ProgramType if item.value == value), None)
    if field == "institution_code":
        schools = institutions_in(value)
        return schools[0] if len(schools) == 1 else None
    return value


def extract_profile(question: str, history: Sequence[ChatTurn]) -> OrientationProfile:
    """Reconstruct only candidate statements from the existing conversation window."""
    values = {}
    pending = None
    for turn in [*history, ChatTurn(role="user", content=question)]:
        if turn.role == "assistant":
            pending = _prompt_field(turn.content)
            continue
        if is_injection(turn.content):
            pending = None
            continue
        fields = {}
        for label, value in _LABEL.findall(turn.content):
            label = label.casefold()
            if label == "bac":
                if section := re.search(r"\bsection\s+([^,]+)", value, re.I):
                    fields["bac_section"] = _field_value("bac_section", section[1])
                if "moyenne" in value.casefold():
                    fields["bac_average"] = _average(value)
            elif field := _FIELDS.get(label):
                fields[field] = _field_value(field, value)
        for field, pattern in _EXPLICIT.items():
            if field not in fields and (
                match := re.search(r"(?:^|[,.;\n])\s*" + pattern, turn.content, re.I)
            ):
                value = match[1]
                if field == "diploma":
                    state = "obtenu" if re.search(r"obtenu|earned", match[0], re.I) else "en cours"
                    value = f"{value} {state}"
                fields[field] = _field_value(field, value)
        if not fields and pending and _short_profile_reply(turn.content, intent_of(turn.content)):
            fields[pending] = _field_value(pending, turn.content)
        values.update(fields)
        pending = None
    return OrientationProfile.model_validate(values)
