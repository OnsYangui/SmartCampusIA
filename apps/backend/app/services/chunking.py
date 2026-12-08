"""SA-45 — Cutting the extracted text into fragments that keep their source.

Structure first: paragraphs are kept whole when they fit, headings ("1.", "Article 3",
"CONDITIONS D'ADMISSION") open a new section, and a fragment never spans two pages, so its page
number stays exact. A paragraph too long for one fragment is cut between sentences, and as a last
resort between words. Consecutive fragments of a section share a short overlap so a sentence cut
at a boundary is still found. Same input, same fragments: the order is deterministic.
"""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from app.services.text_extraction import PageText

# "2.1 Conditions", "3) الشروط", "IV. Frais", "Article 5" — but not "12.5 de moyenne".
_NUMBERED = re.compile(
    r"^(?:(?:\d{1,2}(?:\.\d{1,2})+\.?|\d{1,2}[.)]|[IVXLC]{1,6}[.)])\s+(?![a-zà-ÿ0-9])"
    r"|(?i:article|chapitre|section|titre|annexe)\s+\S+(?:\s|$))"
)
# pypdf returns right-to-left lines in visual order: "1. التسجيل" comes out as ". التسجيل1",
# and a Latin word written before it moves to the front ("ISB . الإجازة4").
_RTL_NUMBERED = re.compile(r"^(?:(?P<latin>[^؀-ۿ\s]+) )?[.)] (?P<title>.*[؀-ۿ])(?P<n>\d{1,2})$")
_SENTENCE_END = re.compile(r"(?<=[.!?;؟؛])\s+")
_NOISE = re.compile(r"^[\W\d_]*$")  # page numbers, rules, lone bullets
MAX_HEADING_CHARS = 120
# A phone, e-mail, rate or price: a heading saying one must not vanish when nothing follows it.
_VALUE = re.compile(r"@|\d\s?(?:%|€|DT\b)|(?<!\d)\d{2}[ .]\d{2,3}[ .]\d{2,3}")
_NUMBERING = re.compile(r"^\d{1,2}[.)] ")


@dataclass(frozen=True)
class Chunk:
    position: int  # order in the document, from 0
    page_number: int
    section_title: str | None
    content: str

    def embedding_text(self) -> str:
        """What the model reads: the heading gives the fragment its context."""
        return f"{self.section_title}\n{self.content}" if self.section_title else self.content


def _heading(line: str) -> str | None:
    """The heading in reading order, or None when the line is ordinary text."""
    if len(line) > MAX_HEADING_CHARS:
        return None
    if rtl := _RTL_NUMBERED.match(line):
        latin = f" {rtl['latin']}" if rtl["latin"] else ""
        return f"{rtl['n']}. {rtl['title'].strip()}{latin}"
    if line.endswith((".", ",", ";")):
        return None
    letters = [c for c in line if c.isalpha()]
    # Every letter a capital: Arabic letters have no case, so "DC-SC-17 معايير" is not shouting.
    shouting = len(letters) >= 4 and all(c.isupper() for c in letters)
    return line if _NUMBERED.match(line) or shouting else None


def _blocks(text: str) -> Iterator[tuple[str, str]]:
    """("heading", line) or ("text", paragraph), in reading order."""
    for paragraph in text.split("\n\n"):
        lines: list[str] = []
        for line in paragraph.split("\n"):
            if _NOISE.match(line) and not _VALUE.search(line):
                continue
            if heading := _heading(line):
                if lines:
                    yield "text", " ".join(lines)
                    lines = []
                yield "heading", heading
            else:
                lines.append(line)
        if lines:
            yield "text", " ".join(lines)


def _pieces(paragraph: str, max_chars: int) -> Iterator[str]:
    """The paragraph itself, or sentences, or word runs, each at most max_chars."""
    if len(paragraph) <= max_chars:
        yield paragraph
        return
    for sentence in _SENTENCE_END.split(paragraph):
        if len(sentence) <= max_chars:
            yield sentence
            continue
        run = ""
        for word in sentence.split(" "):
            while len(word) > max_chars:  # a single endless token (URL, table residue)
                if run:
                    yield run
                    run = ""
                yield word[:max_chars]
                word = word[max_chars:]
            if run and len(run) + 1 + len(word) > max_chars:
                yield run
                run = word
            else:
                run = f"{run} {word}" if run else word
        if run:
            yield run


def _tail(text: str, overlap: int) -> str:
    """Last words of a fragment, at most `overlap` characters, starting on a word."""
    if overlap == 0 or len(text) <= overlap:
        return text if overlap else ""
    tail = text[-overlap:]
    space = tail.find(" ")
    return tail[space + 1 :] if space != -1 else tail


def chunk_pages(pages: Sequence[PageText], max_chars: int, overlap: int) -> list[Chunk]:
    chunks: list[Chunk] = []
    section: str | None = None
    bare = False  # the current heading has no text under it yet
    orphans: list[str] = []  # values of such headings, kept for the next text

    def orphan(heading: str | None) -> None:
        if heading and _VALUE.search(heading):
            orphans.append(_NUMBERING.sub("", heading))

    for page in pages:
        current = ""
        for kind, block in _blocks(page.text):
            if kind == "heading":
                if current:
                    chunks.append(Chunk(len(chunks), page.number, section, current))
                if bare:
                    orphan(section)
                current, section, bare = "", block[:255], True
                continue
            bare = False
            if orphans:
                block = " ".join([*orphans, block])
                orphans.clear()
            # Room for the overlap and its separator, so a fragment never exceeds max_chars.
            for piece in _pieces(block, max_chars - overlap - 1):
                if current and len(current) + 1 + len(piece) > max_chars:
                    chunks.append(Chunk(len(chunks), page.number, section, current))
                    current = _tail(current, overlap)
                current = f"{current} {piece}" if current else piece
        if current:
            chunks.append(Chunk(len(chunks), page.number, section, current))
    if bare:
        orphan(section)
    if orphans:
        chunks.append(Chunk(len(chunks), pages[-1].number, None, " ".join(orphans)))
    return chunks
