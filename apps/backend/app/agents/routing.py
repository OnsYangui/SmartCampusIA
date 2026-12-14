import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.agents.registry import ADMISSION_TOOL, CONSULT_TOOL, FEES_TOOL, PROGRAM_TOOL
from app.agents.tools.programs import ResolvedProgram, words
from app.schemas.chat import ChatTurn
from app.services.intent import institutions_in, intent_of

_CONDITIONS = re.compile(
    r"\b(?:conditions? d['’ ](?:admission|accès|entrée)|pr[ée]requis"
    r"|(?:admission|entry) requirements?|entry criteria|شروط القبول)\b",
    re.IGNORECASE,
)
_JOIN = re.compile(
    r"\s+(?:et|and|و)\s+(?=(?:quels?|quelles?|what|which|les|des|du|the|"
    r"documents?|pièces?|papiers?|paperwork|conditions?|prérequis|tarifs?|frais|fees|"
    r"informations?)\b)|\s*[;?]\s*",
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
_FEES = re.compile(
    r"\b(?:combien (?:coûte|coute)|how much (?:is|does)|tarifs?|frais(?: d['’]inscription)?"
    r"|tuition(?: fees)?|fees?|مصاريف|معاليم)\b",
    re.IGNORECASE,
)
_PROGRAM = re.compile(
    r"\b(?:fiche|informations?|d[ée]tails?|details|information)\s+(?:sur|about)\s+"
    r"(?:(?:la|le|les|the)\s+|l['’])?",
    re.IGNORECASE,
)
_BROWSE = re.compile(
    r"\b(?:(?:quelles?|liste des|chercher|rechercher)\s+(?:les\s+)?"
    r"(?:formations|fili[èe]res|programmes|sp[ée]cialit[ée]s|licences|mast[èe]res|masters)"
    r"|(?:which|what|list)\s+(?:the\s+)?(?:programs|programmes|degrees))\b",
    re.IGNORECASE,
)
_OFFER = re.compile(
    r"\b(?:proposez[- ]vous|offrez[- ]vous|avez[- ]vous|y a[- ]t[- ]il|existe[- ]t[- ]il|"
    r"do you (?:offer|have))\s+(?:(?:une?|des|la|le|a|an|the)\s+|l['’])?",
    re.I,
)
_YEAR = re.compile(r"\b([0-9]{4})\s*[-–/]\s*([0-9]{4})\b")
_YEAR_LEAD = re.compile(r"\s*(?:(?:pour|en|in|for)\s*)?(?:l['’]ann[ée]e\s+)?$", re.I)
_ARTICLE = re.compile(r"^(?:(?:la|le|les|the)\s+|l['’])", re.I)
_PROGRAMME_LEVEL = re.compile(
    r"\b(?:licence|master|mast[èe]re|bachelor|cycle pr[ée]paratoire|ing[ée]nieur)\b", re.I
)
_AVAILABILITY = re.compile(
    r"^(?:est-ce que\s+)?(?:(?:la|le|une?)\s+)?(.+?)\s+"
    r"(?:(?:est\s+)?(?:disponible|propos[ée]e?)|existe)"
    r"(\s+(?:à|at|chez)\s+.+)?$",
    re.I,
)
_DOCUMENTARY_QUOTE = re.compile(
    r"\b(?:selon|dans|d['’]apr[èe]s|according to|in)\s+(?:le|la|les|ce|cette|the|this)\s+"
    r"(?:document|guide|page|brochure|r[èe]glement)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ToolRequest:
    name: str
    arguments: dict
    document_question: str | None = None
    ambiguous_scope: bool = False


def _without_institution(query: str) -> tuple[str, str | None]:
    institution = _INSTITUTION.search(query)
    if institution:
        return query[: institution.start()].strip(), institution[1]
    return query, None


def _target_words(value: str) -> tuple[str, ...]:
    return tuple(word for word in words(value) if word not in {"en", "de", "du", "in"})


def document_scope(question: str) -> tuple[list[str], tuple[str, ...]]:
    codes = institutions_in(question)
    target = _TARGET.search(question)
    if not target:
        return codes, ()
    query, institution = _without_institution(
        _LEAD.sub("", question[target.start() :]).strip(" .,:?!؟")
    )
    if institution and institution not in codes:
        codes.append(institution)
    return codes, _target_words(query) if _PROGRAMME_LEVEL.search(query) or _CODE.fullmatch(
        query
    ) else ()


def matches_document_programme(
    program: ResolvedProgram,
    schools: list[str],
    target: tuple[str, ...],
    *,
    catalogue_scoped: bool,
) -> bool:
    if schools and schools != [program.institution_code]:
        return False
    if target == _target_words(program.code):
        return True  # Public programme codes are unique across institutions.
    return (bool(schools) or not catalogue_scoped) and target == _target_words(program.name)


def asks_for_documentary_quote(question: str) -> bool:
    return bool(_DOCUMENTARY_QUOTE.search(question))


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
        query, institution = _without_institution(query)
        arguments = {}
        if institution:
            arguments["institution_code"] = institution
        if 0 < len(query) <= 100 and any(char.isalnum() for char in query):
            arguments["program_query"] = query
            return ToolRequest(ADMISSION_TOOL, arguments, document)
    return None


def catalogue_request(question: str) -> ToolRequest | None:
    parts = [part.strip() for part in _JOIN.split(question) if part.strip()]
    documents = [part for part in parts if intent_of(part) == "documents"]
    if len(documents) > 1:
        return ToolRequest(PROGRAM_TOOL, {}, ambiguous_scope=True)
    document = documents[0] if documents else None
    business = [part for part in parts if intent_of(part) != "documents"]
    if len(business) > 1:
        requests = [catalogue_request(part) for part in business]
        if all(request and request.name == PROGRAM_TOOL for request in requests):
            if len(requests) > 3 or any(request.ambiguous_scope for request in requests):
                return ToolRequest(PROGRAM_TOOL, {}, ambiguous_scope=True)
            return ToolRequest(
                PROGRAM_TOOL, {"searches": [request.arguments for request in requests]}, document
            )
    admission = admission_request(question)
    if len(parts) == 1 and admission and not asks_for_documentary_quote(question):
        return admission
    targets, sections = [], []
    academic_years = set()
    for part in parts:
        if part == document or asks_for_documentary_quote(part):
            continue
        if request := admission_request(part):
            sections.append("admission")
            targets.append(request.arguments)
        elif (match := _CONDITIONS.search(part)) and not part[match.end() :].strip():
            sections.append("admission")
        elif intent_of(part) == "fees" and (match := _FEES.search(part)):
            sections.append("fees")
            tail = part[match.end() :].strip(" .,:?!؟")
            if year := _YEAR.search(tail):
                academic_years.add(f"{year[1]}-{year[2]}")
                tail = f"{_YEAR_LEAD.sub('', tail[: year.start()])}{tail[year.end() :]}".strip()
            lead = _LEAD.match(tail)
            query = tail[lead.end() :].strip() if lead else _ARTICLE.sub("", tail)
            # A generic price question stays with the existing clarification path.
            if query and (
                lead
                or match[0].lower().startswith(("combien", "how much"))
                or _CODE.fullmatch(query)
            ):
                query, institution = _without_institution(query)
                args = {"program_query": query}
                if institution:
                    args["institution_code"] = institution
                targets.append(args)
        elif match := _PROGRAM.search(part):
            query, institution = _without_institution(part[match.end() :].strip(" .,:?!؟"))
            if query:
                sections.append("program")
                args = {"program_query": query}
                if institution:
                    args["institution_code"] = institution
                targets.append(args)
        elif match := _OFFER.search(part):
            query, institution = _without_institution(part[match.end() :].strip(" .,:?!؟"))
            if _PROGRAMME_LEVEL.search(query) or _CODE.fullmatch(query):
                sections.append("program")
                args = {"program_query": query}
                if institution:
                    args["institution_code"] = institution
                targets.append(args)
        elif (match := _AVAILABILITY.fullmatch(part)) and _PROGRAMME_LEVEL.search(match[1]):
            query, institution = _without_institution(f"{match[1]}{match[2] or ''}")
            sections.append("program")
            args = {"program_query": query}
            if institution:
                args["institution_code"] = institution
            targets.append(args)

    if not targets and admission and sections:
        targets.append(admission.arguments)
    if not targets and sections and document and (target := _TARGET.search(document)):
        query = _LEAD.sub("", document[target.start() :]).strip(" .,:?!؟")
        query, institution = _without_institution(query)
        targets.append(
            {"program_query": query, **({"institution_code": institution} if institution else {})}
        )
    if not targets:
        listing = next(
            (
                part
                for part in parts
                if not asks_for_documentary_quote(part) and _BROWSE.search(part)
            ),
            None,
        )
        if listing and (match := _BROWSE.search(listing)):
            institution_codes = institutions_in(listing)
            if len(institution_codes) > 1:
                return ToolRequest(PROGRAM_TOOL, {}, ambiguous_scope=True)
            tail = listing[match.end() :].strip(" .,:?!؟")
            tail, institution = _without_institution(f" {tail}")
            args = {"browse": True}
            noun = match[0].casefold().split()[-1]
            if noun == "licences":
                args["program_type"] = "licence"
            elif noun in {"mastères", "masteres", "masters"}:
                args["program_type"] = "mastere"
            if institution or institution_codes:
                args["institution_code"] = institution or institution_codes[0]
            if field := re.match(r"\s*(?:en|dans|in)\s+(.+)$", tail, re.IGNORECASE):
                args["program_query"] = field[1]
            return ToolRequest(PROGRAM_TOOL, args, document)
        return None

    sections = tuple(dict.fromkeys(sections))
    if not sections:
        return admission
    tool = {"admission": ADMISSION_TOOL, "fees": FEES_TOOL, "program": PROGRAM_TOOL}[sections[0]]
    args = dict(targets[0])
    if len(sections) > 1:
        tool = CONSULT_TOOL
        args["sections"] = sections
    if len(academic_years) == 1 and "fees" in sections:
        args["academic_year"] = next(iter(academic_years))
    target_words = {_target_words(str(target["program_query"])) for target in targets}
    institutions = {
        target["institution_code"] for target in targets if "institution_code" in target
    }
    if document:
        doc_schools, doc_target = document_scope(document)
        if not doc_schools and doc_target:
            target_words.add(doc_target)
    ambiguous_scope = len(target_words) > 1 or len(institutions) > 1 or len(academic_years) > 1
    if len(institutions) == 1:
        args["institution_code"] = institutions.pop()
    return ToolRequest(tool, args, document, ambiguous_scope)


def fee_follow_up(question: str, previous: str) -> str:
    year = _YEAR.search(previous) if _YEAR.search(question) is None else None
    scope = f" en {year[1]}-{year[2]}" if year else ""
    return f"Tarifs pour {question.strip(' .?!؟')}{scope}"


def catalogue_choice(question: str, history: Sequence[ChatTurn]) -> ToolRequest | None:
    """A candidate can answer the assistant's clarification with one of the listed codes."""
    code = question.strip(" .?!؟").upper()
    if len(history) < 2 or _CODE.fullmatch(code) is None:
        return None
    previous, choices = history[-2:]
    if (
        previous.role == "user"
        and choices.role == "assistant"
        and f"({code}, " in choices.content
        and (request := catalogue_request(previous.content))
    ):
        return ToolRequest(
            request.name, request.arguments | {"program_query": code}, request.document_question
        )
    return None
