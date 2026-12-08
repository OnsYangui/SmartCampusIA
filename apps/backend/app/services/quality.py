"""T16 — Warnings on official documents. A person decides: nothing is removed automatically."""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

from app.services.guards import is_injection

_PLACEHOLDER = re.compile(r"lorem ipsum|dolor sit amet|consectetur adipiscing", re.IGNORECASE)
# Header written by the page collector: it differs between two copies of the same page.
_COLLECTED = re.compile(r"Source : \S+ · relevé le \S+ · SHA-256 \w+")
MIN_WORDS = 30
SAME_TEXT = 0.8  # share of common five-word sequences


@dataclass(frozen=True)
class SourceText:
    key: str
    title: str
    url: str | None
    text: str


@dataclass(frozen=True)
class Issue:
    kind: str  # placeholder_text, instructions, very_short, title_mismatch, duplicate
    detail: str = ""


def _stems(value: str) -> set[str]:
    plain = unicodedata.normalize("NFD", value.lower()).encode("ascii", "ignore").decode()
    return {word[:5] for word in re.findall(r"[a-z]{5,}", plain)}


_GENERIC = _stems(
    "licence nationale mastere master genie ingenieur formation tunisie international school "
    "business institut technology universite programme propos"
)


def _sequences(text: str) -> set[tuple[str, ...]]:
    words = text.lower().split()
    return {tuple(words[i : i + 5]) for i in range(len(words) - 4)}


def quality_issues(sources: Sequence[SourceText]) -> dict[str, list[Issue]]:
    """Issues by source key; sources without any are left out."""
    found: dict[str, list[Issue]] = {}
    bodies = {s.key: _COLLECTED.sub("", s.text) for s in sources}
    sequences = {s.key: _sequences(bodies[s.key]) for s in sources}
    for position, source in enumerate(sources):
        body = bodies[source.key]
        issues = found.setdefault(source.key, [])
        if _PLACEHOLDER.search(body):
            issues.append(Issue("placeholder_text"))
        if is_injection(body):
            issues.append(Issue("instructions"))
        if len(body.split()) < MIN_WORDS:
            issues.append(Issue("very_short"))
        if source.url:
            slug = _stems(source.url.rstrip("/").rsplit("/", 1)[-1].replace("-", " ")) - _GENERIC
            title = _stems(source.title) - _GENERIC
            if slug and title and not slug & title:
                issues.append(Issue("title_mismatch", source.url))
        for other in sources[position + 1 :]:
            mine, theirs = sequences[source.key], sequences[other.key]
            if mine and theirs and len(mine & theirs) / len(mine | theirs) >= SAME_TEXT:
                issues.append(Issue("duplicate", other.title))
                found.setdefault(other.key, []).append(Issue("duplicate", source.title))
    return {key: issues for key, issues in found.items() if issues}
