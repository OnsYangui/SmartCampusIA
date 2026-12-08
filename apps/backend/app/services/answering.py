"""SA-54 — Answers grounded in the official documents (hybrid RAG).

question → bge-m3 + hybrid search (SA-46/53) → evidence within a budget → Ollama JSON answer →
citations checked against the evidence. Only an answer with at least one valid citation is
"answered"; otherwise the student is told that no official source supports it. An answer that
claims to be grounded but cites nothing valid is replaced, so an uncited fact never gets through.
"""

import json
import logging
import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.schemas.chat import ChatTurn
from app.services.chat import reply
from app.services.embeddings import EmbeddingError, EmbeddingUnavailableError
from app.services.indexing import Embedder
from app.services.retrieval import Passage, render_context, search

logger = logging.getLogger(__name__)

Status = Literal["answered", "no_evidence"]
SEARCH_LIMIT = 8  # candidates retrieved
MAX_PASSAGES = 5  # passages shown to the model (recall@5 is what the benchmark measures)
MAX_CONTEXT_CHARS = 6000  # ~1 500 tokens of excerpts: fits the 4 096-token window with history
MIN_SIMILARITY = 0.30  # below every answerable question of the benchmark (lowest 0.375)
_MARKER = re.compile(r"\s*\[(\d{1,2})\]")
_ARABIC = re.compile(r"[؀-ۿ]")
_ARABIZI = re.compile(r"\b\w*[a-z][379]\w*\b|\b[379][a-z]\w*\b", re.IGNORECASE)
_ENGLISH = re.compile(r"\b(the|what|which|how|is|are|can|do|does|i|my|you)\b", re.IGNORECASE)

# Repeated at the end of the turn: facing French excerpts, a small model drifts to French.
REPLY_IN = {
    "fr": "Réponds en français.",
    "en": "Answer in English.",
    "ar": "أجب بالعربية، بنفس لهجة السؤال (فصحى أو دارجة تونسية).",
    "arabizi": "Jaweb b l'arabizi tounsi (7rouf latiniya), kima ktib e-talib.",
}

NO_EVIDENCE = {
    "fr": "Je n'ai trouvé aucune information officielle pour répondre à cette question. "
    "Contactez directement l'IIT ou l'ISB pour une réponse fiable.",
    "en": "I could not find any official information to answer this question. "
    "Please contact IIT or ISB directly for a reliable answer.",
    "ar": "لم أجد أي معلومة رسمية للإجابة عن هذا السؤال. يرجى الاتصال مباشرة بالمعهد.",
    "arabizi": "Ma l9itech ma3louma rasmiya bech njewbek 3al so2al hedha. "
    "Ettasel directement bel IIT walla ISB.",
}


@dataclass(frozen=True)
class Citation:
    number: int  # the [n] of the answer, position of the passage in `passages`
    fragment_id: uuid.UUID
    document_id: uuid.UUID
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


def language_of(text: str) -> str:
    """Language of the fallback message: Arabic script, Arabizi, English, else French."""
    letters = [c for c in text if c.isalpha()]
    if letters and sum(bool(_ARABIC.match(c)) for c in letters) / len(letters) > 0.3:
        return "ar"
    if _ARABIZI.search(text):
        return "arabizi"
    return "en" if len(_ENGLISH.findall(text)) >= 2 else "fr"


def select_evidence(passages: Sequence[Passage]) -> list[Passage]:
    """Best passages first, unrelated ones dropped, within the excerpt budget."""
    chosen: list[Passage] = []
    used = 0
    for passage in passages:
        if passage.similarity is not None and passage.similarity < MIN_SIMILARITY:
            continue
        if len(chosen) == MAX_PASSAGES or used + len(passage.content) > MAX_CONTEXT_CHARS:
            break
        chosen.append(passage)
        used += len(passage.content)
    return chosen


def parse_answer(content: str, evidence: list[Passage], question: str) -> GroundedAnswer:
    """Keeps only citations of passages the model was shown; refuses uncited grounded claims."""
    try:
        data = json.loads(content)
        text = str(data["answer"]).strip()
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
    if grounded and valid:
        citations = [_citation(n, evidence[n - 1]) for n in valid]
        return GroundedAnswer("answered", text, citations, evidence)
    if grounded or not text:
        text = NO_EVIDENCE[language_of(question)]
    return GroundedAnswer("no_evidence", text, [], evidence)


def _citation(number: int, passage: Passage) -> Citation:
    return Citation(
        number=number,
        fragment_id=passage.fragment_id,
        document_id=passage.document_id,
        document_title=passage.document_title,
        document_version=passage.document_version,
        page_number=passage.page_number,
        section_title=passage.section_title,
        source_url=passage.source_url,
    )


def _retrieve(session: Session, embed: Embedder, question: str) -> list[Passage]:
    try:
        [vector] = embed([question])
    except (EmbeddingUnavailableError, EmbeddingError) as exc:
        # Without the embedding model the assistant still answers, but cannot cite anything.
        logger.warning("Retrieval skipped: %s", exc)
        return []
    return search(session, question, vector, limit=SEARCH_LIMIT)


async def answer(
    session: Session,
    settings: Settings,
    embed: Embedder,
    question: str,
    history: Sequence[ChatTurn] = (),
    summary: str | None = None,
) -> GroundedAnswer:
    passages = await run_in_threadpool(_retrieve, session, embed, question)
    evidence = select_evidence(passages)
    context = render_context(evidence) + "\n\n" + REPLY_IN[language_of(question)]
    content = await reply(settings, question, list(history), summary, context)
    return parse_answer(content, evidence, question)
