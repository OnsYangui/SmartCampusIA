"""Claim-level grounding: each sentence of a model answer is judged against what it cites.

The deterministic guards compare figures and names; they accept "classes start on 1 October" when
the page says it is the enrolment deadline. The local model judges meaning: 27 of 28 hand-labelled
claims right and no false one accepted, where bge-m3 similarity reached 21 (2026-12-08).
"""

import json
import logging
import re
from collections.abc import Sequence

import httpx

from app.core.config import Settings
from app.services.retrieval import Passage

logger = logging.getLogger(__name__)

PROMPT = (
    "You check one sentence against official excerpts. supported is true when the excerpts state "
    "the same fact, even in another language or in other words. A different event (a deadline is "
    "not a start date), a condition of another programme, an added detail or a guess is false. "
    'Advice such as "this programme suits you" is true when the excerpts state what it rests on.'
)
# 28 labelled pairs: all 13 off-topic answers caught, 2 of 15 good ones rejected (2026-12-08).
RELEVANCE_PROMPT = (
    "You check whether a draft answer gives the information the student asked for. addresses is "
    "true when it answers the question, even partly or in another language. It is false when it "
    "talks about something else: other facts about the school, fees when something else was asked, "
    "or other programmes than the field asked about. When two things are asked and one is "
    "answered, it is true. The question may be Tunisian Arabic in Latin letters (9boul = "
    "admission, na9ra = study, formation mta3 X = a programme about X)."
)
# "Durée : non précisée" reports what is missing: no excerpt can state it, so it is not judged.
_ABSENCE = re.compile(
    r"(?i)(?:non|pas) (?:précisée?s?|indiquée?s?|mentionnée?s?)|"
    r"not (?:specified|stated|mentioned|provided)|غير (?:محدد|مذكور)"
)
MAX_CLAIMS = 8  # bounds the latency of a long list
_MARKER = re.compile(r"\[(\d{1,2})\]")
# Sentences and lines; a number's dot ("1. Licence") and a marker after the dot do not break.
_BREAK = re.compile(r"(?<=[.!?؟])(?<!\d\.)\s+(?!\[\d)|\n+")


def claims(text: str) -> list[str]:
    return [part.strip() for part in _BREAK.split(text) if part and part.strip()]


def names_its_source(claim: str, title: str) -> bool:
    """A list item that only names the page it cites: the judge has nothing to compare."""
    words = set(re.findall(r"[^\W\d_]{3,}", _MARKER.sub("", claim).lower()))
    return bool(words) and words <= set(re.findall(r"[^\W\d_]{3,}", title.lower()))


def is_checked(claim: str) -> bool:
    """Lead-ins, questions back and very short fragments assert nothing on their own."""
    words = re.findall(r"\w+", _MARKER.sub("", claim))
    if _ABSENCE.search(claim) and len(words) <= 12:
        return False
    return not claim.endswith((":", "?", "؟")) and (len(words) >= 4 or bool(_MARKER.search(claim)))


async def judge(settings: Settings, claim: str, excerpts: str) -> bool:
    """False only on a clear "unsupported": a judge that fails leaves the other guards in charge."""
    return await _verdict(
        settings, PROMPT, "supported", f"Excerpts:\n{excerpts}\n\nSentence: {claim}"
    )


async def addresses(settings: Settings, question: str, answer: str) -> bool:
    """False only when the answer is clearly about something else than what was asked."""
    draft = _MARKER.sub("", answer).strip()[:2000]
    return await _verdict(
        settings, RELEVANCE_PROMPT, "addresses", f"Question: {question}\nDraft answer: {draft}"
    )


async def _verdict(settings: Settings, rules: str, key: str, user: str) -> bool:
    body = {
        "model": settings.ollama_model,
        "stream": False,
        "think": False,
        "format": {
            "type": "object",
            "properties": {key: {"type": "boolean"}},
            "required": [key],
        },
        "keep_alive": settings.ollama_keep_alive,
        "messages": [
            {"role": "system", "content": rules},
            {"role": "user", "content": user},
        ],
        "options": {"temperature": 0, "num_predict": 30, "num_ctx": settings.ollama_num_ctx},
    }
    try:
        async with httpx.AsyncClient(
            base_url=settings.ollama_base_url, timeout=settings.ollama_timeout_seconds
        ) as client:
            response = await client.post("/api/chat", json=body)
            response.raise_for_status()
        return json.loads(response.json()["message"]["content"])[key] is not False
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        logger.warning("Claim not verified: %s", exc)
        return True


async def unsupported(
    settings: Settings, text: str, passages: Sequence[Passage], cited: Sequence[int]
) -> list[str]:
    """The claims of `text` that the excerpts they cite do not state."""
    wrong: list[str] = []
    checked = 0
    for claim in claims(text):
        if not is_checked(claim) or checked == MAX_CLAIMS:
            continue
        checked += 1
        numbers = [int(n) for n in _MARKER.findall(claim)] or list(cited)
        if any(
            names_its_source(claim, p.document_title)
            for n, p in enumerate(passages, start=1)
            if n in numbers
        ):
            continue
        excerpts = "\n\n".join(
            f"{p.document_title} — {p.section_title or ''}\n{p.content}"
            for n, p in enumerate(passages, start=1)
            if n in numbers
        )
        if excerpts and not await judge(settings, _MARKER.sub("", claim).strip(), excerpts[:6000]):
            wrong.append(claim)
    return wrong


def without(text: str, wrong: Sequence[str]) -> str:
    """`text` minus the unsupported claims; empty when only lead-ins would remain."""
    kept = text
    for claim in wrong:
        kept = kept.replace(claim, "")
    kept = "\n".join(line.strip() for line in kept.split("\n") if line.strip(" -•*\t."))
    return kept if any(is_checked(c) for c in claims(kept)) else ""
