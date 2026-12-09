import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.agents.registry import ADMISSION_TOOL
from app.schemas.chat import ChatTurn
from app.services.intent import intent_of

_CONDITIONS = re.compile(
    r"\b(?:conditions? d['’ ](?:admission|accès|entrée)|pr[ée]requis"
    r"|(?:admission|entry) requirements?|entry criteria|شروط القبول)\b",
    re.IGNORECASE,
)
_JOIN = re.compile(
    r"\s+(?:et|and|و)\s+(?=(?:quels?|quelles?|what|which|les|des|du|the|"
    r"documents?|pièces?|papiers?|paperwork|conditions?|prérequis)\b)|\s*[;?]\s*",
    re.IGNORECASE,
)
_LEAD = re.compile(
    r"^\s*(?:(?:pour|de|du|des|for|of|to)\s+|de\s+l['’]|:\s*)"
    r"(?:(?:la|le|les|the)\s+|l['’])?",
    re.IGNORECASE,
)
_INSTITUTION = re.compile(r"\s+(?:à|at|chez)\s+(?:[lL]['’])?([A-Z0-9-]{2,10})$")
_CODE = re.compile(r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+", re.IGNORECASE)
_TARGET = re.compile(r"\s+(?:pour|for)\s+", re.IGNORECASE)


@dataclass(frozen=True)
class ToolRequest:
    name: str
    arguments: dict[str, str]
    document_question: str | None = None


def admission_request(question: str) -> ToolRequest | None:
    """Recognize a targeted request and derive arguments from the candidate's words."""
    parts = [part for part in _JOIN.split(question) if part.strip()]
    for part in parts:
        match = _CONDITIONS.search(part)
        if match is None or intent_of(part) != "admission":
            continue
        document = next(
            (other for other in parts if other != part and intent_of(other) == "documents"),
            None,
        )
        tail = part[match.end() :]
        if not tail.strip() and document and (target := _TARGET.search(document)):
            tail = document[target.start() :]
        lead = _LEAD.match(tail)
        query = tail[lead.end() :].strip(" .,:?!؟") if lead else tail.strip(" .,:?!؟")
        if lead is None and _CODE.fullmatch(query) is None:
            continue
        institution = _INSTITUTION.search(query)
        arguments = {}
        if institution:
            arguments["institution_code"] = institution[1]
            query = query[: institution.start()].strip()
        if 0 < len(query) <= 100 and any(char.isalnum() for char in query):
            arguments["program_query"] = query
            return ToolRequest(ADMISSION_TOOL, arguments, document)
    return None


def admission_choice(question: str, history: Sequence[ChatTurn]) -> ToolRequest | None:
    """A candidate can answer the assistant's clarification with one of the listed codes."""
    code = question.strip(" .?!؟").upper()
    if len(history) < 2 or _CODE.fullmatch(code) is None:
        return None
    previous, choices = history[-2:]
    if (
        previous.role == "user"
        and choices.role == "assistant"
        and f"({code}, " in choices.content
        and (request := admission_request(previous.content))
    ):
        return ToolRequest(ADMISSION_TOOL, {"program_query": code}, request.document_question)
    return None
