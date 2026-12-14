"""SA-54 — Answers grounded in the official documents (hybrid RAG).

question → bge-m3 + hybrid search (SA-46/53) → evidence within a budget → Ollama JSON answer →
citations checked against the evidence. Only an answer with at least one valid citation is
"answered"; otherwise the student is told that no official source supports it. An answer that
claims to be grounded but cites nothing valid is replaced, so an uncited fact never gets through.

Follow-up questions ("et pour l'ISB ?") are searched with a vector nudged towards the previous
question of the same conversation, without any extra model call; the model gets the conversation.
"""

import html
import json
import logging
import math
import re
import time
import uuid
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Literal

from pydantic import ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.agents import configuration, enrollment
from app.agents.orientation_profile import extract_profile, lacks_requested_value, wants_orientation
from app.agents.policy import VISITOR, Actor
from app.agents.registry import (
    ADMISSION_TOOL,
    FEES_TOOL,
    ORIENTATION_TOOL,
    PROGRAM_TOOL,
    ToolUnavailable,
    TurnTools,
    tool_available,
)
from app.agents.routing import (
    ToolRequest,
    asks_for_documentary_quote,
    catalogue_choice,
    catalogue_request,
    document_scope,
    fee_follow_up,
    matches_document_programme,
)
from app.agents.tools.discrepancies import contradictory_documents
from app.agents.tools.orientation import OrientationResult
from app.agents.tools.programs import CatalogueResult
from app.core.config import Settings
from app.core.security import Principal
from app.models import Institution
from app.models.documents import Document, DocumentFragment, student_visible
from app.schemas.agent_config import AgentState
from app.schemas.catalog import ProgramType
from app.schemas.chat import ChatConfirmation, ChatProcedure, ChatTurn, SummaryLine
from app.services import knowledge, verification
from app.services.chat import SYSTEM_PROMPT, reply, room_for_history, stream_reply
from app.services.embeddings import EmbeddingError, EmbeddingUnavailableError
from app.services.guards import (
    checked_values,
    is_greeting,
    is_injection,
    leaks_prompt,
    passage_values,
    unsupported_claims,
    unsupported_terms,
    unsupported_values,
)
from app.services.indexing import Embedder
from app.services.intent import (
    compared_sides,
    institutions_in,
    intent_of,
    is_incomplete,
    nearest_intent,
    search_query,
    subject_of,
    wants_international,
)
from app.services.llm_gate import gate
from app.services.replies import (
    ACK,
    ARABIZI_LEAD,
    ASK_FEES,
    ASK_PROFILE,
    ASK_PROGRAMME,
    CAPABILITY,
    CONTACT,
    DERJA_LEAD,
    DISPUTED_FEES_NOTE,
    FAREWELL,
    FEES_NOTE,
    GREETING,
    LAUGHTER,
    NO_AMOUNT,
    PENDING_PAGE_NOTE,
    PERIOD_NOTE,
    SOURCE_NOTE,
    THANKS,
    UNCLEAR,
)
from app.services.retrieval import STOPWORDS, Passage, render_context, search

logger = logging.getLogger(__name__)

# Progress of a streamed answer: ("stage", {"name": …}) then ("delta", {"text": …}).
Emit = Callable[[str, dict], Awaitable[None]]

Status = Literal["answered", "no_evidence", "clarification", "smalltalk"]
SEARCH_LIMIT = 8  # candidates retrieved
MAX_PASSAGES = 5  # passages shown to the model (recall@5 is what the benchmark measures)
MAX_CONTEXT_CHARS = 6000  # ~1 500 tokens of excerpts: fits the 4 096-token window with history
MIN_SIMILARITY = 0.30  # below every answerable question of the benchmark (lowest 0.375)
HISTORY_WEIGHT = 0.3  # share of the previous question in a follow-up's search vector
_MARKER = re.compile(r"\s*\[(\d{1,2})\]")
# A question that leans on the previous one: it starts with "and" (FR, EN, Arabizi, Arabic
# prefix و) or points back ("ses", "its", "hedha"), or it has at most one significant word.
_FOLLOW_UP = re.compile(
    r"^\s*(?:(?:et|and|mais|aussi|also|what about|how about|w|wel|ou|zeda)\b|و(?!ين))"
    r"|\b(?:ses|sa|son|leur|its|it|ça|hedha|hethi|hedhi|هذا|هذه|هذي)\b"
    # "cette formation", "that program": a bare "cette année" is not a reference.
    r"|\b(?:ce|cet|cette)\s+(?:formation|filière|licence|mastère|master|diplôme|programme|"
    r"spécialité|cursus|école|établissement)\b"
    r"|\b(?:this|that)\s+(?:program(?:me)?|degree|course|school|major|master)\b"
    # "its …" glued to the word in Tunisian: mta3ha, fiha, معلومها.
    r"|\b(?:mta3ha|mta3hom|mta3ou|fiha|feha)\b|(?:فيها|متاعها|متاعو|متاعهم|معلومها|مدتها)",
    re.IGNORECASE,
)
_ARABIC = re.compile(r"[؀-ۿ]")
_ARABIZI = re.compile(r"\b\w*[a-z][379]\w*\b|\b[379][a-z]\w*\b", re.IGNORECASE)
# Words that mark a language on their own; Arabizi is often typed without any digit.
_ARABIZI_WORDS = frozenset(
    "famma fama chnouwa chnoua chnowa chnia kifech kifeh bech besh lazem lezem yelzem nheb "  # noqa: SIM905
    "najem nejem andkom andi andhom chkoun chkon barcha barsha waktech winou mouch moch fel mel "
    "lel kima aslema aaslema 3aslema inti chnouma chnowma eli elli mawjoudin "
    "el w win winou jey ken khedma".split()
)
_DERJA_WORDS = frozenset(
    "قداش وقداش شنوة شنية فما فمة وفما باش متاع متاعكم متاعها كيفاش وقتاش نحب عندكم يلزم "  # noqa: SIM905
    "يلزمني شكون علاش برشا توا موش تقريو نجم ننجم تنجم ينجم الباك زادة اللي وين بقداه "
    "بقداش قداه وقتاه كيفاه علاه فماش الوراق نقرا يقرا القراية قراية نخدمو نترشح نترسم "
    "باهي".split()
)
_ENGLISH_WORDS = frozenset(
    "the what which how is are can do does i my you where when who why there any tell about me "  # noqa: SIM905
    "of and with have has should would much many need fees fee tuition cost pricing "
    "scholarship scholarships internship internships duration length available degree "
    "degrees opportunities requirements criteria apply after career careers job jobs "
    "study teach entry engineering".split()
)
_FRENCH_WORDS = frozenset(
    "le la les de des du un une est il elle et ou pas que qui pour dans sur aux au comment "  # noqa: SIM905
    "quel quelle quels quelles combien je vous mon mes".split()
)

_SWITCHED = re.compile(r"الـ\s*[A-Za-z]")

# Repeated at the end of the turn: facing French excerpts, a small model drifts to French.
REPLY_IN = {
    "fr": "Réponds en français.",
    "en": "Answer in English.",
    "ar": "أجب بالعربية، بنفس لهجة السؤال (فصحى أو دارجة تونسية). "
    "اكتب أسماء الوثائق والتكوينات كما هي بالفرنسية في المقتطف.",
    "arabizi": "Réponds en français simple et court (la question est en arabizi tunisien).",
}
REPLY_IN["derja"] = REPLY_IN["ar"]

# A question asking for a list was refused whenever the excerpts could not give all of it.
LIST_RULE = (
    "La question demande une liste : nomme les formations ou spécialités présentes dans les "
    "extraits, avec leur numéro [n], et précise que la liste peut être incomplète. Si elle porte "
    "sur un domaine qu'aucun extrait ne couvre, dis-le sans lister d'autres formations."
)

NO_EVIDENCE = {
    "fr": "Je n'ai trouvé aucune information officielle pour répondre à cette question. "
    "Contactez directement l'IIT ou l'ISB pour une réponse fiable.",
    "en": "I could not find any official information to answer this question. "
    "Please contact IIT or ISB directly for a reliable answer.",
    "ar": "لم أجد أي معلومة رسمية للإجابة عن هذا السؤال. يرجى الاتصال مباشرة بالمعهد.",
    "derja": "ما لقيتش معلومة رسمية باش نجاوبك على السؤال هذا. اتصل مباشرة بالمعهد.",
    "arabizi": "Ma l9itech ma3louma rasmiya bech njewbek 3al so2al hedha. "
    "Ettasel directement bel IIT walla ISB.",
}

_ADMISSION_MESSAGES = {
    "fr": (
        "Cette formation est introuvable dans le catalogue publié.",
        "Les conditions d’admission de cette formation ne sont pas publiées.",
        "Les conditions d’admission sont publiées, "
        "mais aucune information exploitable n’est renseignée.",
    ),
    "en": (
        "This programme was not found in the published catalogue.",
        "The admission requirements for this programme have not been published.",
        "The admission requirements are published, but contain no usable information.",
    ),
    "ar": (
        "لم أجد هذا الاختصاص في الدليل المنشور.",
        "شروط القبول لهذا الاختصاص غير منشورة.",
        "شروط القبول منشورة لكن لا تتضمن معلومات قابلة للاستخدام.",
    ),
}


@dataclass(frozen=True)
class Citation:
    number: int  # the [n] of the answer, position of the passage in `passages`
    fragment_id: uuid.UUID | None  # None for a catalogue record
    document_id: uuid.UUID | None
    document_title: str
    document_version: int
    page_number: int | None
    section_title: str | None
    source_url: str | None


@dataclass(frozen=True)
class GroundedAnswer:
    status: Status
    message: str
    citations: list[Citation] = field(default_factory=list)
    passages: list[Passage] = field(default_factory=list)  # the evidence shown to the model
    guard: str | None = None  # the deterministic check that replaced the model's answer
    language: str = "fr"
    retrieval_ms: int = 0
    generation_ms: int = 0
    confirmation: ChatConfirmation | None = None  # SA-76: an action to confirm
    procedure: ChatProcedure | None = None  # SA-76: progress of a guided procedure


def language_of(text: str) -> str:
    """Reply language: Arabic (MSA or Tunisian Derja), Arabizi, English, else French."""
    words = re.findall(r"\w+", text.lower())
    letters = [c for c in text if c.isalpha()]
    arabic = sum(bool(_ARABIC.match(c)) for c in letters)
    if arabic:
        # "and" and "for" are written onto the next word: وشنوة, لشنوة.
        stems = {*words, *(w[1:] for w in words if w[0] in "ول")}
        # A Tunisian word, or an article glued to a French one (الـ stage), decides even
        # when most letters are Latin. فيه is also standard Arabic, which asks with هل.
        spoken = stems & _DERJA_WORDS or _SWITCHED.search(text)
        if spoken or (stems & {"فيه", "فيها"} and "هل" not in words):
            return "derja"
        if arabic / len(letters) > 0.3:
            return "ar"
    if _ARABIZI.search(text) or _ARABIZI_WORDS.intersection(words):
        return "arabizi"
    english = sum(w in _ENGLISH_WORDS for w in words)
    return "en" if english > sum(w in _FRENCH_WORDS for w in words) else "fr"


def select_evidence(passages: Sequence[Passage]) -> list[Passage]:
    """Best passages first, unrelated ones dropped, within the excerpt budget."""
    usable: list[Passage] = []
    for passage in passages:
        if passage.similarity is not None and passage.similarity < MIN_SIMILARITY:
            continue
        if is_injection(passage.content):
            logger.warning("Excerpt of document %s left out: instructions", passage.document_id)
            continue
        usable.append(passage)
    # Merged after the filters: one hostile or weak chunk must not take its whole page with it.
    chosen: list[Passage] = []
    used = 0
    for passage in one_per_document(usable):
        if len(chosen) == MAX_PASSAGES or used + len(passage.content) > MAX_CONTEXT_CHARS:
            break
        chosen.append(passage)
        used += len(passage.content)
    return chosen


_ABSENT = re.compile(
    r"(?i)^\W*(?:(?:désolé|malheureusement|sorry|unfortunately|للأسف)\W+)?(?:"
    r"(?:aucune? (?:\w+ )?(?:document|extrait|information|source|page|mention))"
    r"|(?:les? (?:extraits?|documents?|sources?|pages?)(?: \w+){0,2} ne "
    r"(?:mentionnent|contiennent|parlent|évoquent|traitent) pas\b)"
    r"|(?:no (?:\w+ )?(?:document|excerpt|information|source|page|mention)\b)"
    r"|(?:the (?:\w+ )?(?:documents?|excerpts?|sources?|pages?) (?:do|does) not\b)"
    r"|(?:لا (?:توجد|يوجد|تتوفر) (?:أي(?:ة)? )?(?:وثيقة|وثائق|معلومة|معلومات|إشارة|ذكر))"
    r"|(?:لا (?:تذكر|تتضمن|تشير|تحتوي) (?:الوثائق|المقتطفات|المصادر))"
    r")"
)


# Anywhere in the answer, only a flat statement that no source mentions the subject.
_NEVER_MENTIONED = re.compile(
    r"(?i)(?:aucune? (?:extrait|document|source)\w*(?: officiel\w*)? ne "
    r"(?:mentionne|parle|évoque|propose))"
    r"|(?:aucune? formation [^.]{0,40}n.est (?:mentionnée|citée|proposée|indiquée|listée))"
    r"|(?:no (?:official )?(?:document|excerpt|source) mentions)"
    r"|(?:لا توجد (?:أي(?:ة)? )?وثيقة [^.]{0,30}تذكر)"
)


def says_absent(text: str) -> bool:
    """The model itself opens by saying nothing covers the question: what follows is beside it."""
    opening = re.sub(r"(?i)^\W*(?:non|no|لا)\s*[,،]\s*", "", text)
    return bool(_ABSENT.search(opening) or _NEVER_MENTIONED.search(text))


def parse_answer(content: str, evidence: list[Passage], question: str) -> GroundedAnswer:
    """Keeps only citations of passages the model was shown; refuses uncited grounded claims."""
    try:
        data = json.loads(content)
        text = plain_text(str(data["answer"])).strip()
        grounded = data.get("grounded") is True
        raw = data.get("citations")
    except (ValueError, KeyError, TypeError):
        # Not the requested JSON: kept as an ungrounded reply (greeting, clarifying question).
        text, grounded, raw = content.strip(), False, []
    listed = [int(n) for n in raw if str(n).isdigit()] if isinstance(raw, list) else []

    numbers = [int(n) for n in _MARKER.findall(text)] + listed
    valid = list(dict.fromkeys(n for n in numbers if 1 <= n <= len(evidence)))
    text = _MARKER.sub(
        lambda m: m.group(0) if grounded and int(m.group(1)) in valid else "", text
    ).strip()
    language = language_of(question)

    def result(status: Status, message: str, **extra) -> GroundedAnswer:
        extra.setdefault("passages", evidence)
        return GroundedAnswer(status, message, language=language, **extra)

    if leaks_prompt(text, SYSTEM_PROMPT):
        return result("no_evidence", NO_EVIDENCE[language], guard="prompt_leak")
    if grounded and says_absent(text):
        return result("no_evidence", NO_EVIDENCE[language], guard="off_topic")
    if unsupported_values(text, question, evidence):
        return result("no_evidence", NO_EVIDENCE[language], guard="unsupported_value")
    if unsupported_terms(text, question, evidence):
        return result("no_evidence", NO_EVIDENCE[language], guard="unsupported_term")
    trimmed = None
    if grounded and unsupported_claims(text, question, evidence):
        # Only the sentences at fault go; what the sources do state stays useful.
        wrong = [c for c in verification.claims(text) if unsupported_claims(c, question, evidence)]
        text = verification.without(text, wrong)
        if not text or unsupported_claims(text, question, evidence):
            return result("no_evidence", NO_EVIDENCE[language], guard="unsupported_claim")
        trimmed = "claims_removed"
        marked = {int(n) for n in _MARKER.findall(text)}
        valid = [n for n in valid if n in marked] or valid
    if grounded and valid:
        # A value found only in an excerpt the model did not cite: that excerpt is cited too.
        known = set().union(*(passage_values(evidence[n - 1]) for n in valid))
        for value in checked_values(text):
            if value not in known:
                for number, candidate in enumerate(evidence, start=1):
                    if value in passage_values(candidate):
                        valid.append(number)
                        known |= passage_values(candidate)
                        break
        citations = [_citation(n, evidence[n - 1]) for n in valid]
        return result("answered", text, citations=citations, guard=trimmed)
    if text and not grounded and is_greeting(question):
        return result("smalltalk", text)
    if text and not grounded and text.rstrip().endswith(("?", "؟")):
        return result("clarification", text)
    # Neither supported nor a question back: the refusal is ours, never the model's wording.
    return result("no_evidence", NO_EVIDENCE[language])


def renumbered(result: GroundedAnswer) -> GroundedAnswer:
    """Cited passages come first, so the person reads [1], [2]… and never a lone [3]."""
    cited = sorted(c.number for c in result.citations)
    if not cited:
        return result
    new = {old: number for number, old in enumerate(cited, start=1)}

    def renumber(marker: re.Match) -> str:
        old = int(marker.group(1))
        return marker.group(0).replace(f"[{old}]", f"[{new.get(old, old)}]")

    rest = [p for n, p in enumerate(result.passages, start=1) if n not in new]
    return replace(
        result,
        message=_MARKER.sub(renumber, result.message),
        citations=sorted(
            (replace(c, number=new[c.number]) for c in result.citations), key=lambda c: c.number
        ),
        passages=[result.passages[n - 1] for n in cited] + rest,
    )


def wrong_script(text: str, language: str) -> bool:
    """Arabic letters for a Latin-script question, or the reverse."""
    arabic = len(_ARABIC.findall(text))
    latin = len(re.findall(r"[a-zA-ZÀ-ÿ]", text))
    return arabic > latin if language in ("fr", "en", "arabizi") else latin > 2 * arabic


def _citation(number: int, passage: Passage) -> Citation:
    return Citation(
        number=number,
        fragment_id=passage.fragment_id,
        document_id=passage.document_id,
        document_title=html.unescape(passage.document_title),
        document_version=passage.document_version,
        page_number=passage.page_number,
        section_title=passage.section_title,
        source_url=passage.source_url,
    )


def previous_question(question: str, history: Sequence[ChatTurn]) -> str | None:
    """The question that gave the subject when this one is a follow-up, else None.

    After "Et la durée ?", "Et les frais ?" still leans on the question before both.
    """
    asked = [turn.content for turn in history if turn.role == "user"]
    if not asked or not _is_follow_up(question):
        return None
    # "Et pour l'architecture ?" leans back but names its own field: it is the new subject.
    return next((q for q in reversed(asked) if subject_of(q) or not _is_follow_up(q)), asked[-1])


def _is_follow_up(question: str) -> bool:
    words = [w for w in re.findall(r"\w+", question.lower()) if len(w) > 1]
    significant = [w for w in words if w not in STOPWORDS]
    return bool(_FOLLOW_UP.search(question)) or len(significant) <= 1


def query_vector(embed: Embedder, question: str, history: Sequence[ChatTurn]) -> list[float]:
    """Embedding of the question, nudged towards the previous one for a follow-up.

    Measured on 17 follow-ups: putting the previous question in front of the text pulled the
    search to the old subject (MRR 0.84 -> 0.60); adding 0.3 of its vector keeps the current
    question dominant (MRR 0.85). One embedding call either way.
    """
    previous = previous_question(question, history)
    if previous is None:
        return embed([question])[0]
    current, before = embed([question, previous])
    mixed = [c + HISTORY_WEIGHT * b for c, b in zip(current, before, strict=True)]
    norm = math.sqrt(sum(x * x for x in mixed)) or 1.0
    return [x / norm for x in mixed]


SMALL_TALK = {
    "greeting": GREETING,
    "capability": CAPABILITY,
    "thanks": THANKS,
    "farewell": FAREWELL,
    "ack": ACK,
    "laughter": LAUGHTER,
}
_AMOUNT = re.compile(r"\d[\d\s.,]*\s?(?:DT\b|TND|dinars?\b|€|EUR\b|دينار)", re.IGNORECASE)
_HOW_MUCH = re.compile(
    r"combien|how much|9a?dd?e(?:ch|h)|قداش|\bكم\b|montant|\bprix\b|tarif|price|cost",
    re.IGNORECASE,
)
_SENTENCE = re.compile(r"(?<=[.!?؟])\s+|\n+")


_PRICE_WORDS = re.compile(
    r"frais|co[uû]t|scolarit|tarif|\bprix\b|montant|par an\b|per year|\bfees?\b|tuition"
    r"|معاليم|رسوم|سنوي|fel 3am",
    re.IGNORECASE,
)
_BIG_NUMBER = re.compile(r"(?<![\w/.,-])(\d{1,3}(?:[ .,\u00a0\u202f]\d{3})+|\d{3,6})(?![\w/-])")


def amounts(text: str) -> list[str]:
    """Prices of a text: with a currency, or a large number in a sentence about money."""
    text = re.sub(r"https?://\S+", " ", text)
    found = _AMOUNT.findall(text)
    for sentence in _SENTENCE.split(text):
        if _PRICE_WORDS.search(sentence):
            for raw in _BIG_NUMBER.findall(sentence):
                value = int(re.sub(r"\D", "", raw))
                if not 1900 <= value <= 2100:
                    found.append(raw)
    return found


# Words by which a question not routed as "fees" still asks about money.
_MONEY_ASKED = re.compile(
    r"frais|co[uû]t|tarif|\bprix\b|montant|bourse|remise|paiement|payer|fee|tuition|price|"
    r"scholarship|discount|pay\b|nkhall|flous|معاليم|رسوم|منحة|تخفيض|نخلص|دفع",
    re.IGNORECASE,
)


# Words that say what period an amount covers. The model must not add one of its own.
_PERIOD_WORDS = re.compile(
    r"\s*(?:"
    r"\bannuel(?:le)?s?\b|\bannual(?:ly)?\b|\byearly\b|\bmensuel(?:le)?s?\b|\bmonthly\b"
    r"|\b(?:par|chaque) (?:an|année|mois|semestre)\b(?: (?:universitaire|scolaire))?"
    r"|\b(?:per|each|a) (?:academic )?(?:year|month|semester)\b|/\s?(?:an|mois|year|month)\b"
    r"|\bau total\b|\ben tout\b|\bin total\b|\btotale?s?\b|\boverall\b"
    r"|(?:ال)?[إا]جمالي(?:ة|ا|اً)?|(?:ال)?جملي(?:ة)?|بالكامل|في المجموع"
    r"|(?:ال)?(?:سنوي|شهري)(?:ة|ا|اً)?|كل (?:عام|سنة|شهر)"
    r"|(?:في |ب|لل)(?:ال)?(?:عام|سنة|شهر)(?!\w)(?: (?:ال)?(?:جامعي|دراسي))?(?!\s*\d{4})"
    r"|\b(?:fel|fil|bel|kol) ?(?:3am|chhar|char)\b"
    r")",
    re.IGNORECASE,
)
_PAGE_MONTHS = re.compile(r"/\s*\d+\s*mois")  # "776DT/9 mois", as some pages write it


def _figures(text: str) -> set[str]:
    return {re.sub(r"\D", "", n) for n in re.findall(r"\d{1,3}(?:[ .,  ]?\d{3})*", text)}


_PERIOD_KINDS = (  # the same period said in another way or language
    ("month", re.compile(r"mensu|mois|month|شهر|chh?ar", re.IGNORECASE)),
    ("semester", re.compile(r"semest", re.IGNORECASE)),
    ("year", re.compile(r"annu|\ban\b|année|year|سنو|عام|سنة|3am", re.IGNORECASE)),
)


def _period_kind(words: str) -> str:
    return next((kind for kind, p in _PERIOD_KINDS if p.search(words)), "total")


def stated_periods(message: str, sources: Sequence[str], intent: str) -> tuple[str, bool]:
    """The answer without any period the pages do not write beside the same amount.

    The second value says that the answer gives an amount whose period no page states.
    """
    priced = amounts(message)
    if not priced:
        return message, False
    quoted = _figures(" ".join(priced))
    near: list[tuple[str, set[str]]] = []  # each period of the pages with the figures around it
    for text in sources:
        for pattern in (_PERIOD_WORDS, _PAGE_MONTHS):
            for found in pattern.finditer(text):
                window = text[max(found.start() - 40, 0) : found.end() + 40]
                near.append((_period_kind(found.group()), _figures(window)))
    stated = any(figures & quoted for _, figures in near)

    parts = re.split(f"({_SENTENCE.pattern})", message)
    for index in range(0, len(parts), 2):
        sentence = parts[index]
        if not (intent == "fees" or amounts(sentence) or _PRICE_WORDS.search(sentence)):
            continue
        about = _figures(" ".join(amounts(sentence))) or quoted

        def keep(found: re.Match, about: set[str] = about) -> str:
            kind = _period_kind(found.group())
            return found.group() if any(k == kind and f & about for k, f in near) else ""

        parts[index] = _PERIOD_WORDS.sub(keep, sentence)
    return "".join(parts), not stated


def consistent(result: GroundedAnswer, intent: str, asked: str) -> GroundedAnswer:
    """The kind of answer must match the kind of question."""
    if result.status != "answered":
        return result
    sentences = [s for s in _SENTENCE.split(result.message) if s.strip()]
    if sentences and all(s.rstrip().endswith(("?", "؟")) for s in sentences):
        return replace(result, status="clarification", citations=[])
    if intent == "fees" and _HOW_MUCH.search(asked) and not amounts(result.message):
        return replace(result, status="no_evidence", citations=[], guard="no_amount")
    unasked = intent in ("other", "comparison", "orientation") and not _MONEY_ASKED.search(asked)
    if intent in ("admission", "documents", "careers", "programmes") or unasked:
        kept = [s for s in sentences if not amounts(s)]
        if len(kept) < len(sentences):
            if not kept:
                return replace(
                    result,
                    status="no_evidence",
                    message=NO_EVIDENCE[result.language],
                    citations=[],
                    guard="off_topic",
                )
            return replace(result, message=" ".join(kept))
    return result


def unknown_words(session: Session | None, question: str) -> bool:
    """A lone Latin word, not asked as a question, that no published page contains."""
    words = re.findall(r"\w{2,}", question.lower())
    if session is None or len(words) != 1 or question.rstrip().endswith(("?", "؟")):
        return False
    if _ARABIC.search(question):  # the pages are French: they cannot tell
        return False
    if subject_of(question) or institutions_in(question) or knowledge.level_in(question):
        return False
    found = session.execute(
        select(DocumentFragment.id)
        .join(Document, Document.id == DocumentFragment.document_id)
        .where(DocumentFragment.is_current, *student_visible())
        .where(or_(*[DocumentFragment.content.ilike(f"%{word}%") for word in words]))
        .limit(1)
    ).first()
    # With nothing published there is nothing to compare with.
    anything = (
        select(DocumentFragment.id)
        .join(Document, Document.id == DocumentFragment.document_id)
        .where(DocumentFragment.is_current, *student_visible())
        .limit(1)
    )
    return found is None and session.execute(anything).first() is not None


# "the institute", "there": the school named earlier is meant.
_THAT_SCHOOL = re.compile(
    r"المعهد|المؤسسة|المدرسة|\bl'institut\b|\bl'école\b|\bl'établissement\b|"
    r"\bthe (?:institute|school)\b|"
    r"\bel (?:institut|ma3had|ecole)\b",
    re.IGNORECASE,
)
_ABROAD_PAGE = re.compile(r"internationa|mobilit|erasmus", re.IGNORECASE)
_CAREER_TEXT = re.compile(r"Métier\s*\d|débouchés|DOMAINES D.ACTIVIT", re.IGNORECASE)
CHUNKS_PER_DOCUMENT = 2
COMPARE_QUERY = "présentation de l'établissement, domaines d'études et formations proposées"


def useful_history(question: str, history: Sequence[ChatTurn]) -> list[ChatTurn]:
    """The last exchange for a follow-up, nothing otherwise: old answers get copied."""
    return list(history[-2:]) if previous_question(question, history) else []


def institution_for(question: str, intent: str, history: Sequence[ChatTurn]) -> list[str]:
    """Schools named in the question, else the one named earlier when the question leans on it."""
    if named := institutions_in(question):
        return named
    leans = (
        _THAT_SCHOOL.search(question)
        or previous_question(question, history)
        or intent in ("documents", "admission", "fees", "contact")
    )
    if not leans:
        return []
    for turn in reversed(history):
        if turn.role == "user" and (named := institutions_in(turn.content)):
            return named if len(named) == 1 else []
    return []


# A question that asks what a programme contains is answered from its page, not by a list.
_INSIDE = re.compile(
    r"(?:spécialit|spécialisation|option|parcours)\w* (?:du|de la|de l'|dans)|"
    r"\b(?:inside|within) the\b",
    re.IGNORECASE,
)
_LIST_WORDS = re.compile(
    r"formations?\b|filières?|spécialit|programmes?\b|\bdegrees?\b|\bprograms?\b|"
    r"الاختصاصات|التخصصات|الشعب|التكوينات|إجازات|الإجازات",
    re.IGNORECASE,
)


# Documents asked for a named occasion have their own page: no programme to ask about.
_OCCASION = re.compile(
    r"entretien|interview|bourse|scholarship|\bstage|internship|visa|concours|مقابلة|منحة|تربص",
    re.IGNORECASE,
)


def context_subject(question: str, intent: str, history: Sequence[ChatTurn]) -> str | None:
    """The field already discussed, for a question that cannot stand without one."""
    if intent not in ("documents", "admission", "fees", "careers"):
        return None
    named = institutions_in(question)
    for turn in reversed(history):
        if turn.role != "user":
            continue
        if named and institutions_in(turn.content) not in ([], named):
            return None  # the person moved to the other school
        if found := subject_of(turn.content):
            return found
        if intent_of(turn.content) not in ("documents", "admission", "fees", "careers"):
            return None  # another topic came in between
    return None


# Pages whose fee another official page contradicts (docs/verite-sources.md), until the school
# settles it. ponytail: a constant for one known case; a catalogue field if more appear.
DISPUTED_FEE_PAGES = {"https://iit.tn/filieres-ingenieur/cycle-preparatoire/"}


def pending_pages(result: GroundedAnswer, language: str) -> GroundedAnswer:
    """The school publishes these under /test/: shown, never presented as current or confirmed."""
    if result.status != "answered" or not any(
        "/test/" in (c.source_url or "") for c in result.citations
    ):
        return result
    return replace(result, message=f"{result.message}\n{PENDING_PAGE_NOTE[language]}")


# Adaptive length and shape: the default is the system rule (five short sentences at most).
EXPLAIN_RULE = (
    "Explique avec des mots simples, en trois à cinq phrases, seulement à partir des extraits."
)
COMPARE_RULE = (
    "Compare les deux formations : pour chacune, deux ou trois points tirés de son extrait "
    "(prérequis, durée, contenu), en liste courte. N'attribue jamais à l'une un point de l'autre, "
    "dis ce que les extraits ne précisent pas, ne parle pas des frais et ne dis pas laquelle est "
    "meilleure."
)
ORIENT_RULE = (
    "Conseil d'orientation : propose au plus trois formations des extraits adaptées au profil, "
    "avec pour chacune la raison et le prérequis écrits dans son extrait. N'en propose aucune dont "
    "le prérequis ne correspond pas. Ne parle pas des frais. Termine par une question sur ses "
    "centres d'intérêt."
)
_EXPLAIN = re.compile(
    r"expli(?:que|cation)|c'est quoi|qu'est[- ]ce qu|explain|what is\b|what would i|"
    r"فس[ّ]?رلي|فسر|شنوة (?:هي|هو)\b|ما (?:هي|هو)\b|fass?er|chnowa (?:hiya|houwa|ya3mel)",
    re.IGNORECASE,
)
_HOLDS_A_DEGREE = re.compile(
    r"(?:j'ai|apr[eè]s|i have|i hold|after|3andi|jetni|ba3d|عندي|بعد)\W+(?:\w+\W+){0,2}?"
    r"(?:licence|bachelor|إجازة|اجازة|الإجازة|الاجازة|ليسانس)",
    re.IGNORECASE,
)
_HOLDS_A_BAC = re.compile(r"\bbac\b|baccalaur|الباك|باك|بكالوريا", re.IGNORECASE)
_NO_IDEA = re.compile(
    r"je ne sais pas|aucune id[ée]e|i don'?t know|not sure|ما نعرفش|مانيش عارف|"
    r"ma na3refch|manich 3aref",
    re.IGNORECASE,
)


def suited(passages: Sequence[Passage], question: str) -> list[Passage]:
    """Programme pages only, at the level the person can enter."""
    pages = [p for p in passages if knowledge.is_programme_title(p.document_title)]
    if _HOLDS_A_DEGREE.search(question):
        return [p for p in pages if knowledge.level_of(p) == "mastere"] or pages
    if _HOLDS_A_BAC.search(question):
        return [p for p in pages if knowledge.level_of(p) != "mastere"] or pages
    return pages


def plain_text(text: str) -> str:
    """The chat shows plain text: HTML entities and Markdown signs would be read as such."""
    text = re.sub(r"(?m)^\s*#{1,4}\s+|\*\*|__", "", html.unescape(text))
    return re.sub(r"(?m)^(\s*)\*\s+", r"\1- ", text)


# "556DT/9 mois" is how a fee is quoted: the model read it as the length of the programme.
_FEE_PERIOD = re.compile(r"(?<=[T€])\s*/\s*9\s*mois\*?")


ENTRY_RULE = (
    "La question porte sur l'accès : réponds avec les conditions, la procédure ou les pièces "
    "demandées, pas avec la durée, les frais ou le contenu. Si les extraits ne le disent pas, "
    "dis-le."
)
# Open questions are where an answer drifts; the other kinds have their own consistency rules.
RELEVANCE_CHECKED = ("other", "programmes")


AMOUNT_RULE = "Recopie chaque montant avec sa devise, sans conversion ni équivalence."


def fee_notes(language: str, urls: list[str | None]) -> str:
    """What must follow any amount read from a web page."""
    disputed = DISPUTED_FEE_PAGES.intersection(urls)
    extra = f"\n{DISPUTED_FEES_NOTE[language]}" if disputed else ""
    return FEES_NOTE[language] + extra


def structured(
    session: Session | None,
    question: str,
    intent: str,
    subject: str | None,
    codes: list[str],
    language: str,
) -> GroundedAnswer | None:
    """An answer built from published records, when they clearly cover the question."""
    if session is None:
        return None
    level = knowledge.level_in(question)
    # "International fees" is a column of the fee block, not a question about mobility.
    if intent != "fees" and (wants_international(question) or _INSIDE.search(question)):
        return None
    found = None
    if intent == "admission":
        found = knowledge.admission(session, subject, level, codes, language)
    elif intent == "fees":
        found = knowledge.fees(session, subject, level, codes, language) or knowledge.page_fees(
            session, subject, level, codes, language
        )
    if found is None:
        return None
    message, sources = found
    return GroundedAnswer(
        "answered",
        message,
        citations=[_citation(n, p) for n, p in enumerate(sources, start=1)],
        passages=sources,
        language=language,
    )


def relevant(
    passages: Sequence[Passage], intent: str, question: str, subject: str | None = None
) -> list[Passage]:
    """Leaves out mobility pages and career lists when the question is not about them."""
    abroad = wants_international(question)
    return [
        p
        for p in passages
        if (abroad or not _ABROAD_PAGE.search((p.source_url or "").split(".tn/")[-1]))
        # The page of another programme says nothing about the one asked about.
        and not (
            subject
            and knowledge.is_programme_title(p.document_title)
            and not knowledge.in_field(p.document_title, subject)
        )
        and not (
            intent == "programmes" and _CAREER_TEXT.search(f"{p.section_title or ''} {p.content}")
        )
    ]


RANK_SHIFT = 4  # places a programme page moves for what was recognised in the question


def preferred(passages: Sequence[Passage], subject: str | None, level: str | None) -> list[Passage]:
    """Programme pages of the field asked about come forward, those of another level go back.

    Nothing is removed, and pages that are not about one programme keep their place.
    """

    def place(item: tuple[int, Passage]) -> tuple[int, int]:
        position, p = item
        moved = position
        if knowledge.is_programme_title(p.document_title):
            if subject and knowledge.in_field(p.document_title, subject):
                moved -= RANK_SHIFT
            if level and knowledge.level_of(p) not in (level, "architecture"):
                moved += RANK_SHIFT
        return moved, position

    return [p for _, p in sorted(enumerate(passages), key=place)]


def one_per_document(passages: Sequence[Passage]) -> list[Passage]:
    """One numbered source per page, with its best chunks together."""
    merged: dict[uuid.UUID, Passage] = {}
    chunks: dict[uuid.UUID, int] = {}
    for p in passages:
        first = merged.get(p.document_id)
        if first is None:
            merged[p.document_id] = p
            chunks[p.document_id] = 1
        elif chunks[p.document_id] < CHUNKS_PER_DOCUMENT:
            merged[p.document_id] = replace(first, content=f"{first.content}\n{p.content}")
            chunks[p.document_id] += 1
    return list(merged.values())


def _normalised(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vector)) or 1.0
    return [x / norm for x in vector]


def _retrieve(
    session: Session,
    embed: Embedder,
    question: str,
    history: Sequence[ChatTurn],
    intent: str = "other",
    codes: Sequence[str] = (),
    *,
    program_id: uuid.UUID | None = None,
) -> list[Passage]:
    try:
        vector = query_vector(embed, question, history)
        subject = previous_question(question, history) or ""
        extra = search_query(f"{question} {subject}", intent)
        if extra and _ARABIC.search(question) and subject_of(f"{question} {subject}"):
            # The pages are French: an Arabic vector pulled the search to unrelated programmes.
            vector = embed([extra])[0]
        elif extra:
            mixed = zip(vector, embed([extra])[0], strict=True)
            vector = _normalised([a + b for a, b in mixed])
        pair = compared_sides(question) if intent == "comparison" else None
        sided = [
            (side, embed([f"{side} {subject_of(side) or ''}".strip()])[0]) for side in pair or ()
        ]
        compare = embed([COMPARE_QUERY])[0] if intent == "comparison" and not pair else None
    except (EmbeddingUnavailableError, EmbeddingError) as exc:
        # Without the embedding model the assistant still answers, but cannot cite anything.
        logger.warning("Retrieval skipped: %s", exc)
        return []
    ids = {code: key for key, code in session.execute(select(Institution.id, Institution.code))}
    if len(codes) == 1 and codes[0] not in ids:
        return []  # An unknown explicit institution cannot become an unscoped search.
    if compare is not None:  # each school gets its own search, so neither is crowded out
        sides = [
            one_per_document(
                relevant(
                    search(session, COMPARE_QUERY, compare, institution_id=key, limit=12),
                    intent,
                    question,
                )
            )[:2]
            for key in ids.values()
        ]
        return [p for pair in zip(*sides, strict=False) for p in pair]
    only = ids.get(codes[0]) if len(codes) == 1 else None
    if sided:  # each programme gets its own search, so neither is crowded out
        found: list[Passage] = []
        for side, side_vector in sided:
            pages = one_per_document(
                suited(search(session, side, side_vector, institution_id=only, limit=40), question)
            )
            field = subject_of(side)
            own = [p for p in pages if field and knowledge.in_field(p.document_title, field)]
            taken = {p.document_id for p in found}
            found += [p for p in own or pages if p.document_id not in taken][:1]
        return found
    if intent == "orientation":
        return suited(search(session, question, vector, institution_id=only, limit=60), question)
    return search(
        session,
        f"{question} {extra}".strip(),
        vector,
        institution_id=only,
        program_id=program_id,
        limit=SEARCH_LIMIT * 2,
    )


def official_sites(session: Session | None, question: str) -> list[str]:
    """Addresses of the catalogue, never of the model; only the institution asked about."""
    if session is None:
        return []
    page = (
        select(func.min(Document.source_uri))
        .where(Document.institution_id == Institution.id, Document.source_type == "web_page")
        .where(*student_visible())
        .scalar_subquery()
    )
    sites = []
    for code, website, imported in session.execute(
        select(Institution.code, Institution.website, page).order_by(Institution.code)
    ):
        if website or imported:
            # No recorded website: the home page of the site the pages were imported from.
            sites.append((code, website or "/".join(imported.split("/")[:3]) + "/"))
    words = set(re.findall(r"\w+", question.upper()))
    asked = [row for row in sites if row[0].upper() in words]
    return [f"{code} : {website}" for code, website in asked or sites]


async def grounded_claims(settings: Settings, result: GroundedAnswer) -> GroundedAnswer:
    """Removes the sentences their own source does not state; refuses when nothing is left."""
    wrong = await verification.unsupported(
        settings, result.message, result.passages, [c.number for c in result.citations]
    )
    if not wrong:
        return result
    logger.info("Claims removed as unsupported: %s", len(wrong))
    kept = verification.without(result.message, wrong)
    if not kept:
        return replace(
            result,
            status="no_evidence",
            message=NO_EVIDENCE[result.language],
            citations=[],
            guard="unsupported_claim",
        )
    marked = {int(n) for n in _MARKER.findall(kept)}
    citations = [c for c in result.citations if c.number in marked] or result.citations
    return replace(result, message=kept, citations=citations, guard="claims_removed")


def _with_catalogue(result: GroundedAnswer, evidence: Passage) -> GroundedAnswer:
    number = len(result.passages) + 1
    section = f" · {evidence.section_title}" if evidence.section_title else ""
    facts = f"{evidence.document_title}{section} [{number}]\n{evidence.content}"
    return replace(
        result,
        status="answered",
        message=f"{result.message}\n\n{facts}" if result.message else facts,
        citations=[*result.citations, _citation(number, evidence)],
        passages=[*result.passages, evidence],
    )


def _catalogue_details(
    answer: GroundedAnswer, lookup: CatalogueResult, document_conflicts: Sequence[Passage] = ()
) -> GroundedAnswer:
    for evidence in lookup.passages:
        answer = _with_catalogue(answer, evidence)
    if (
        lookup.missing
        or lookup.truncated
        or lookup.conflicts
        or document_conflicts
        or lookup.incomplete_searches
    ):
        notes = []
        if lookup.admission_missing_reason:
            _, not_published, no_data = _ADMISSION_MESSAGES.get(
                "ar" if answer.language == "derja" else answer.language,
                _ADMISSION_MESSAGES["fr"],
            )
            notes.append(
                not_published if lookup.admission_missing_reason == "not_published" else no_data
            )
        if "fees" in lookup.missing:
            notes.append(
                "Aucun tarif publié et valide pour cette formation et la période demandée."
            )
        if lookup.truncated:
            notes.append("Résultats partiels. Précisez la recherche ou l’année universitaire.")
        if lookup.incomplete_searches:
            notes.append("Certaines recherches n’ont pas pu être confirmées dans le catalogue.")
        if lookup.conflicts:
            notes.append(
                "Des tarifs publiés se contredisent. "
                "Le montant doit être confirmé par l’établissement."
            )
        if document_conflicts:
            numbers = []
            for passage in document_conflicts:
                index = next(
                    (
                        i
                        for i, shown in enumerate(answer.passages)
                        if shown.fragment_id == passage.fragment_id
                    ),
                    None,
                )
                if index is not None:
                    number = index + 1
                    passages = list(answer.passages)
                    passages[index] = passage
                    answer = replace(answer, passages=passages)
                else:
                    number = len(answer.passages) + 1
                    answer = replace(answer, passages=[*answer.passages, passage])
                if not any(c.number == number for c in answer.citations):
                    answer = replace(
                        answer, citations=[*answer.citations, _citation(number, passage)]
                    )
                numbers.append(f"[{number}]")
            notes.append(
                f"Écart avec les documents {' '.join(numbers)}. "
                "Les données du catalogue priment pour les informations métier."
            )
        return replace(answer, message="\n\n".join(filter(None, [answer.message, *notes])))
    return answer


def _orientation_answer(lookup: OrientationResult, language: str) -> GroundedAnswer:
    if not lookup.recommendations:
        return GroundedAnswer(
            "no_evidence",
            "Je n’ai trouvé aucune formation publiée pour ce domaine et les préférences indiquées. "
            "Quel domaine voisin ou quel établissement souhaites-tu explorer ?",
            language=language,
        )
    result = GroundedAnswer(
        "answered",
        "Voici les formations repérées et leur compatibilité. "
        "La décision finale d’admission appartient à l’établissement.",
        language=language,
    )
    for recommendation in lookup.recommendations:
        result = _with_catalogue(result, recommendation.programme)
        result = replace(result, message=f"{result.message}\n{recommendation.explanation}")
        if recommendation.admission is not None:
            result = _with_catalogue(result, recommendation.admission)
    if lookup.truncated:
        result = replace(
            result,
            message=f"{result.message}\n\nRésultats partiels. Précise le domaine pour affiner.",
        )
    return renumbered(result)


async def _procedure(
    session: Session,
    actor: Actor,
    account: Principal | None,
    question: str,
    history: Sequence[ChatTurn],
    kind: str,
    language: str,
) -> GroundedAnswer:
    """SA-76 — pre-registration or interview booking, guided step by step by the Backend."""
    try:
        turn = await run_in_threadpool(
            enrollment.reply, session, actor, account, question, history, kind
        )
    except ToolUnavailable:
        return GroundedAnswer(
            "no_evidence",
            "Cette démarche n’est pas disponible dans l’assistant pour le moment.",
            guard="tool_unavailable",
            language=language,
        )
    procedure = ChatProcedure.model_validate(turn.procedure) if turn.procedure else None
    if turn.confirmation is None:
        return GroundedAnswer("clarification", turn.message, language=language, procedure=procedure)
    preview = turn.confirmation
    return GroundedAnswer(
        "smalltalk",
        turn.message,
        language=language,
        procedure=procedure,
        confirmation=ChatConfirmation(
            id=preview.id,
            tool=turn.tool,
            action=preview.action,
            summary=[SummaryLine.model_validate(line) for line in turn.summary],
            subtitle=turn.subtitle,
            slot=turn.slot,
            arguments=preview.parameters,
            expires_at=preview.expires_at,
        ),
    )


async def answer(
    session: Session,
    settings: Settings,
    embed: Embedder,
    question: str,
    history: Sequence[ChatTurn] = (),
    summary: str | None = None,
    emit: Emit | None = None,
    *,
    actor: Actor | None = None,
    account: Principal | None = None,
) -> GroundedAnswer:
    """With `emit`, progress is reported; the answer itself is only returned once checked.

    `account`: the signed-in candidate who owns the conversation, for the procedures (SA-76).
    """

    async def stage(name: str) -> None:
        if emit:
            await emit("stage", {"name": name})

    language = language_of(question)
    state = (
        await run_in_threadpool(configuration.read_configuration, session)
        if session is not None
        else AgentState()
    )
    role = actor.principal.role if actor is not None and actor.principal is not None else VISITOR
    if not state.permits(role):
        return GroundedAnswer(
            "no_evidence",
            "L’assistant est désactivé pour cette session.",
            guard="agent_disabled",
            language=language,
        )

    async def documents_enabled() -> bool:
        if session is None:
            return True
        current = await run_in_threadpool(configuration.read_configuration, session)
        return current.permits(role) and current.source_enabled("rag_documents")

    if is_injection(question):
        return GroundedAnswer(
            "no_evidence", NO_EVIDENCE[language], guard="injection", language=language
        )
    if session is not None and actor is not None and (kind := enrollment.flow(question, history)):
        return await _procedure(session, actor, account, question, history, kind, language)
    intent = intent_of(question)
    if intent in SMALL_TALK:
        return GroundedAnswer("smalltalk", SMALL_TALK[intent][language], language=language)
    if session is not None and wants_orientation(question, intent, history):
        profile = extract_profile(question, history)
        if clarification := profile.clarification():
            if lacks_requested_value(question, history):
                return GroundedAnswer(
                    "no_evidence",
                    "Je peux reprendre l’orientation quand tu auras cette information. "
                    "Elle est nécessaire pour limiter la recherche à des formations pertinentes.",
                    language=language,
                )
            return GroundedAnswer("clarification", clarification, language=language)
        await stage("searching")
        try:
            lookup = await run_in_threadpool(
                TurnTools(session, actor).execute, ORIENTATION_TOOL, profile.model_dump(mode="json")
            )
        except ToolUnavailable:
            return GroundedAnswer(
                "no_evidence", NO_EVIDENCE[language], language=language, guard="tool_unavailable"
            )
        return _orientation_answer(lookup, language)
    choice = catalogue_choice(question, history) if session is not None else None
    tool_request = (choice or catalogue_request(question)) if session is not None else None
    nothing_yet = tool_request is None and (
        intent == "unclear" or (not history and is_incomplete(question))
    )
    if (
        tool_request is None
        and not nothing_yet
        and intent == "other"
        and not history
        and await documents_enabled()
    ):
        nothing_yet = await run_in_threadpool(unknown_words, session, question)
    if nothing_yet:
        return GroundedAnswer("clarification", UNCLEAR[language], language=language)
    asked = question
    if (
        intent in ("other", "programmes")
        and history
        and history[-1].content in ASK_FEES.values()
        and not _LIST_WORDS.search(question)
        and (
            session is None
            or subject_of(question)
            or knowledge.level_in(question)
            or re.fullmatch(r"[\w-]+-[\w-]+", question.strip(" .?!؟"))
        )
    ):
        # The reply to our own question: searched with the question it completes, asked once.
        before = next((t.content for t in reversed(history) if t.role == "user"), "")
        intent, asked = (
            "fees",
            fee_follow_up(question, before)
            if session is not None
            else (f"{before} {question}".strip()),
        )
    asked_back = bool(history) and history[-1].content in ASK_PROGRAMME.values()
    # A bare field name replies to us; a new question about the programmes does not.
    if asked_back and intent in ("other", "programmes") and not _LIST_WORDS.search(question):
        before = next((t.content for t in reversed(history) if t.role == "user"), "")
        intent, asked = "documents", f"{before} {question}".strip()
    if (
        intent == "other"
        and embed is not None
        and tool_request is None
        and await documents_enabled()
    ):
        try:
            intent = await run_in_threadpool(nearest_intent, question, embed)
        except (EmbeddingUnavailableError, EmbeddingError) as exc:
            logger.warning("Intent left to the plain search: %s", exc)
    document_program = None
    document_schools = None
    tool_result = None
    document_conflicts = []
    not_found, _, _ = _ADMISSION_MESSAGES.get(
        "ar" if language == "derja" else language, _ADMISSION_MESSAGES["fr"]
    )
    if session is not None and tool_request is None and asked != question:
        tool_request = catalogue_request(asked)
    if session is not None and tool_request is None and not asks_for_documentary_quote(asked):
        schools = institution_for(asked, intent, history)
        if intent == "programmes" or (intent == "comparison" and len(schools) > 1):
            arguments = {"browse": True}
            if subject := subject_of(asked):
                arguments["program_query"] = subject
            if (level := knowledge.level_in(asked)) in ProgramType:
                arguments["program_type"] = level
            if len(schools) == 1:
                arguments["institution_code"] = schools[0]
            tool_request = ToolRequest(PROGRAM_TOOL, arguments, ambiguous_scope=len(schools) > 1)
    if tool_request is not None:
        if tool_request.ambiguous_scope:
            return GroundedAnswer("clarification", ASK_PROGRAMME[language], language=language)
        try:
            tool_result = await run_in_threadpool(
                TurnTools(session, actor).execute, tool_request.name, tool_request.arguments
            )
        except ToolUnavailable:
            return GroundedAnswer(
                "no_evidence", NO_EVIDENCE[language], language=language, guard="tool_unavailable"
            )
        except ValidationError:
            return GroundedAnswer(
                "clarification",
                "Précisez la formation et l’année universitaire (ex. 2026-2027).",
                language=language,
            )
        if tool_result.status == "ambiguous":
            choices = " · ".join(
                f"{item.name} ({item.code}, {item.institution_code})"
                for item in tool_result.choices
            )
            return GroundedAnswer(
                "clarification", f"{ASK_PROGRAMME[language]}\n{choices}", language=language
            )
        if tool_result.status == "not_found" and not tool_request.document_question:
            return GroundedAnswer("no_evidence", not_found, language=language, guard="not_found")
        if tool_request.document_question:
            document_question = tool_request.document_question
            document_schools, target = document_scope(document_question)
            programmes = tool_result.matched_programs
            if tool_result.program is not None:
                programmes = (*programmes, tool_result.program)
            catalogue_scoped = bool(
                tool_request.arguments.get("institution_code")
                or tool_request.arguments.get("searches")
            )
            matches = {
                program.id: program
                for program in programmes
                if matches_document_programme(
                    program, document_schools, target, catalogue_scoped=catalogue_scoped
                )
            }
            if len(matches) == 1:
                document_program = next(iter(matches.values()))
            elif len(document_schools) != 1 or len(matches) > 1:
                return renumbered(
                    _catalogue_details(
                        GroundedAnswer("clarification", ASK_PROGRAMME[language], language=language),
                        tool_result,
                    )
                )
            question = asked = document_question
            intent = "documents"
            history = ()
        else:
            return renumbered(
                _catalogue_details(
                    GroundedAnswer(
                        "no_evidence",
                        "",
                        language=language,
                        guard=(tool_result.admission_missing_reason or "unavailable")
                        if tool_result.status == "unavailable"
                        else None,
                    ),
                    tool_result,
                )
            )
    if document_program is not None:
        codes = [document_program.institution_code]
    elif document_schools is not None:
        codes = document_schools
    else:
        codes = institution_for(asked, intent, history)
    if intent == "documents" and len(codes) > 1:
        return GroundedAnswer("clarification", ASK_PROGRAMME[language], language=language)
    if intent == "orientation" and _NO_IDEA.search(asked) and not subject_of(asked):
        return GroundedAnswer("clarification", ASK_PROFILE[language], language=language)
    if intent == "contact":
        if not await documents_enabled():
            return GroundedAnswer(
                "no_evidence",
                "La consultation des documents est désactivée.",
                guard="source_disabled",
                language=language,
            )
        if session is not None:
            found = await run_in_threadpool(
                knowledge.contacts, session, subject_of(question), codes, language
            )
            if found:
                message, sources = found
                cited = [_citation(n, p) for n, p in enumerate(sources, start=1)]
                return GroundedAnswer(
                    "answered", message, citations=cited, passages=sources, language=language
                )
        sites = (
            await run_in_threadpool(official_sites, session, " ".join(codes))
            if await documents_enabled()
            else []
        )
        message = "\n".join([CONTACT[language], *sites])
        return GroundedAnswer("no_evidence", message, language=language)
    anchor = previous_question(question, history)
    own = subject_of(asked) or subject_of(anchor or "")
    subject = own or context_subject(asked, intent, history)
    # A comparison or a profile names several fields: none of them filters the others out.
    if intent == "orientation" or (intent == "comparison" and compared_sides(asked)):
        subject = None
    documentary_quote = session is not None and asks_for_documentary_quote(asked)
    documentary_fee = documentary_quote and intent == "fees"
    legacy_tool = {
        "admission": ADMISSION_TOOL,
        "fees": FEES_TOOL,
        "programmes": PROGRAM_TOOL,
        "comparison": PROGRAM_TOOL,
        "orientation": ORIENTATION_TOOL,
    }.get(intent)
    if (
        session is not None
        and not documentary_quote
        and legacy_tool
        and not tool_available(state, legacy_tool)
    ):
        return GroundedAnswer(
            "no_evidence",
            "Cette consultation du catalogue est désactivée.",
            guard="source_disabled",
            language=language,
        )
    if session is not None and intent == "fees" and not documentary_fee:
        return GroundedAnswer("clarification", ASK_FEES[language], language=language)
    if (
        document_program is None
        and not documentary_quote
        and intent == "admission"
        and await documents_enabled()
        and (
            records := await run_in_threadpool(
                structured, session, asked, intent, subject, codes, language
            )
        )
    ):
        return pending_pages(renumbered(records), language)
    vague = not (subject or wants_international(asked) or knowledge.level_in(asked))
    if (
        intent == "documents"
        and vague
        and document_program is None
        and not asked_back
        and not _OCCASION.search(asked)
    ):
        clarification = GroundedAnswer("clarification", ASK_PROGRAMME[language], language=language)
        return (
            renumbered(_catalogue_details(clarification, tool_result))
            if tool_result
            else clarification
        )
    if subject and subject not in asked:
        asked = f"{asked} ({subject})"
    if (
        intent == "fees"
        and not subject
        and not documentary_fee
        and not (history and history[-1].content in ASK_FEES.values())
    ):
        return GroundedAnswer("clarification", ASK_FEES[language], language=language)
    started = time.perf_counter()
    await stage("searching")
    if not await documents_enabled():
        unavailable = GroundedAnswer(
            "no_evidence",
            "La consultation des documents est désactivée.",
            guard="source_disabled",
            language=language,
        )
        return (
            renumbered(_catalogue_details(unavailable, tool_result))
            if document_schools is not None and tool_result is not None
            else unavailable
        )
    scope = {"program_id": document_program.id} if document_program else {}
    passages = await run_in_threadpool(
        _retrieve, session, embed, asked, history, intent, codes, **scope
    )
    retrieved = time.perf_counter()
    kept = relevant(passages, intent, asked, subject)
    if intent != "comparison":
        # A follow-up keeps the level it was about. A stated wish keeps its field here
        # without leaving the other programmes out.
        level = knowledge.level_in(asked) or knowledge.level_in(anchor or "")
        kept = preferred(kept, subject or subject_of(asked), level)
    evidence = select_evidence(kept)
    if document_program is not None and tool_result is not None:
        document_conflicts = contradictory_documents(tool_result, evidence)
    if intent != "fees":
        evidence = [replace(p, content=_FEE_PERIOD.sub("", p.content)) for p in evidence]
    history = useful_history(question, history)
    if any(not state.source_enabled(source) for source in configuration.SOURCES):
        history = [turn for turn in history if turn.role == "user"]
    summary = summary if history else None
    instruction = REPLY_IN[language]
    if intent == "programmes":
        instruction = f"{LIST_RULE}\n{instruction}"
    if intent in {"programmes", "comparison"} and document_program is None:
        instruction = (
            "Présente uniquement ce que les documents indiquent. "
            "Ne présente aucune formation comme actuellement proposée sur cette seule base.\n"
            f"{instruction}"
        )
    if intent == "fees":
        instruction = f"{AMOUNT_RULE}\n{instruction}"
    if intent in ("admission", "documents"):
        instruction = f"{ENTRY_RULE}\n{instruction}"
    if document_schools is not None:
        instruction = (
            "Réponds uniquement sur les pièces demandées. "
            "Les informations du catalogue sont traitées séparément.\n"
            f"{instruction}"
        )
    if intent == "orientation":
        instruction = f"{ORIENT_RULE}\n{instruction}"
    elif intent == "comparison" and compared_sides(asked):
        instruction = f"{COMPARE_RULE}\n{instruction}"
    elif intent == "other" and _EXPLAIN.search(question):
        instruction = f"{EXPLAIN_RULE}\n{instruction}"
    if subject:
        instruction = f"La question porte sur : {subject}.\n{instruction}"
    context = render_context(evidence) + "\n\n" + instruction
    # The window is never overrun: the weakest excerpts go before the rules would be truncated.
    while evidence and room_for_history(settings, question, summary, context) < 0:
        evidence.pop()
        context = render_context(evidence) + "\n\n" + instruction
    if gate.busy(settings):
        await stage("queued")
    async with gate.slot(settings):
        await stage("writing")
        if emit is None:
            content = await reply(settings, question, list(history), summary, context)
        else:
            content = ""
            async for piece in stream_reply(settings, question, list(history), summary, context):
                content += piece
        result = parse_answer(content, evidence, question)
        if result.status == "answered" and wrong_script(result.message, language):
            # One more try, without any history that might have pulled the language.
            insist = f"{instruction}\n\n{context}"
            content = await reply(settings, question, [], None, insist)
            second = parse_answer(content, evidence, question)
            if second.status == "answered" and not wrong_script(second.message, language):
                result = second
        result = consistent(result, intent, asked)
        period_unknown = False
        if result.status == "answered":
            cited = {c.document_id for c in result.citations}
            pages = [p.content for p in result.passages if p.document_id in cited]
            message, period_unknown = stated_periods(result.message, pages, intent)
            result = replace(result, message=message)
        if result.status == "answered" and settings.claim_verification:
            result = await grounded_claims(settings, result)
        checked = settings.claim_verification and intent in RELEVANCE_CHECKED
        if (
            checked
            and result.status == "answered"
            and not await verification.addresses(settings, question, result.message)
        ):
            result = replace(
                result,
                status="no_evidence",
                message=NO_EVIDENCE[language],
                citations=[],
                guard="off_question",
            )
    if result.status == "answered":
        # A procedure read from a page that is not the programme's own: its scope is said.
        general = intent in ("documents", "admission") and not (
            subject and any(knowledge.in_field(c.document_title, subject) for c in result.citations)
        )
        if general and result.citations:
            note = SOURCE_NOTE[language].format(result.citations[0].document_title)
            result = replace(result, message=f"{result.message}\n{note}")
        if language == "arabizi":
            result = replace(result, message=f"{ARABIZI_LEAD}\n{result.message}")
        if language == "derja":
            result = replace(result, message=f"{DERJA_LEAD}\n{result.message}")
    if result.status == "answered":
        urls = [c.source_url for c in result.citations]
        if intent == "fees" or _AMOUNT.search(result.message):
            result = replace(result, message=f"{result.message}\n{fee_notes(language, urls)}")
        if period_unknown:
            result = replace(result, message=f"{result.message}\n{PERIOD_NOTE[language]}")
        pages = [c.document_id for c in result.citations if "/contact" in (c.source_url or "")]
        if pages and session is not None and await documents_enabled():
            note = await run_in_threadpool(knowledge.contact_note, session, pages, language)
            result = replace(result, message=f"{result.message}\n{note}")
    if result.guard == "no_amount":
        result = replace(result, message=NO_AMOUNT[language])
    if document_schools is not None and tool_result is not None:
        if tool_result.status == "not_found":
            result = replace(
                result, message=f"{result.message}\n\nRecherche dans le catalogue — {not_found}"
            )
        result = _catalogue_details(result, tool_result, document_conflicts)
    elif (
        session is not None
        and result.status == "answered"
        and intent in {"programmes", "comparison"}
    ):
        result = replace(
            result,
            message=(
                "Informations documentaires. Disponibilité actuelle non vérifiée dans le catalogue."
                f"\n\n{result.message}"
            ),
        )
    if result.status == "no_evidence" and await documents_enabled():
        sites = await run_in_threadpool(official_sites, session, question)
        if sites:
            result = replace(result, message="\n".join([result.message, *sites]))
    return replace(
        pending_pages(renumbered(result), language),
        retrieval_ms=round((retrieved - started) * 1000),
        generation_ms=round((time.perf_counter() - retrieved) * 1000),
    )
