"""Answers built from published records, without the model.

Programme lists come from the titles of published programme pages, admission conditions from the
published, non-demonstration records of the catalogue. Official names stay as published; only
the sentence around them is translated, so nothing can be mistranslated or invented.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from urllib.parse import urlsplit

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import Institution
from app.models.catalog import Program, ProgramFee
from app.models.documents import Document, DocumentFragment, student_visible
from app.services.catalog import offered
from app.services.replies import (
    ADMISSION_LEAD,
    CONTACT_CONFIRMED_NOTE,
    CONTACT_LEAD,
    CONTACT_PENDING_NOTE,
    FEES_LEAD,
    PAGE_FEES_LEAD,
    PAGE_FEES_NOTE,
    PROGRAMMES_LEAD,
    SEVERAL_NUMBERS_NOTE,
)
from app.services.retrieval import Passage

# Field asked about (French name given by intent.subject_of) → words of official titles.
FIELDS = {
    "informatique": r"informati|logiciel|cybers|big data|embarqu",
    "génie civil": r"civil",
    "génie mécanique": r"mecanique",
    "génie électrique et électronique": r"electri|energie|embarqu",
    "génie industriel": r"industri",
    "génie des procédés": r"procedes",
    "architecture": r"architecture",
    "marketing": r"marketing",
    "comptabilité": r"compta|audit",
    "finance": r"financ",
    "droit": r"droit",
    "logistique": r"logisti",
    "gestion": r"gestion|management|business|ressources humaines|logisti",
    "cycle préparatoire": r"preparatoire",
    "cybersécurité et réseaux": r"cyber|reseau",
    "mécatronique": r"mecatro",
    "big data": r"big data",
    "systèmes embarqués et IoT": r"embarqu",
}
LEVELS = {
    "prepa": r"preparatoire|preparatory|\bprepa\b|التحضيري|تحضيري|بريبا",
    "ingenieur": r"ingenieur|\bengineering degree|مهندس|\bm(?:o|ou|u)handes",
    "mastere": r"\bmaste?re?s?\b|\bmba\b|\bmastar\b|ماجستير|ماستر|ماستار",
    "licence": r"\blicences?\b|\bbachelor'?s?\b(?! tracks?)|إجاز|اجاز|ليسانس|\bij[ae]za\b",
}
LEVEL_NAMES = {
    "prepa": "Cycle préparatoire",
    "ingenieur": "Cycle ingénieur",
    "architecture": "Architecture",
    "licence": "Licences",
    "mastere": "Mastères",
}
_PROGRAMME_TITLE = re.compile(
    r"^(licence|mastere|master|mba|cycle|genie|ingenieur|ecole d.architecture|management des)"
)


@dataclass(frozen=True)
class Programme:
    school: str
    level: str
    name: str
    passage: Passage


def plain(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower())
    return unicodedata.normalize("NFC", re.sub(r"[̀-ͯ]", "", decomposed))


def level_in(question: str) -> str | None:
    text = plain(question)
    return next((level for level, p in LEVELS.items() if re.search(p, text)), None)


def is_programme_title(title: str) -> bool:
    text = plain(title)
    return bool(_PROGRAMME_TITLE.search(text)) and not re.search(r"\bold\b|\bcopy\b", text)


def in_field(title: str, subject: str) -> bool:
    return bool(re.search(FIELDS.get(subject, re.escape(plain(subject))), plain(title)))


def _name(title: str) -> str:
    name = re.sub(r"\s*(-\s*International School.*|en Tunisie.*|à Sfax)$", "", title).strip()
    name = re.sub(r"^(Cycle Ingénieur|Ingénieur)\s+(?=Génie)", "", name)
    # The list is already grouped by level: the same programme titled with and without it is one.
    prefix = r"^(Licence( nationale)?|Mastère( Professionnel)?)( en)?\s+"
    return re.sub(prefix, "", name, flags=re.IGNORECASE)


def _level(title: str, url: str) -> str:
    text = plain(title)
    if "preparatoire" in text:
        return "prepa"
    if "architecture" in text:
        return "architecture"
    if re.match(r"(mastere|master|mba)", text):
        return "mastere"
    if text.startswith("licence") or "/licences/" in url or text.startswith("management des"):
        return "licence"
    return "ingenieur"


def level_of(passage: Passage) -> str:
    return _level(passage.document_title, passage.source_url or "")


def _passages(session: Session, *where) -> list[tuple[str, Passage]]:
    """The first current excerpt of each published web page, with its school."""
    rows = session.execute(
        select(Institution.code, Document, DocumentFragment)
        .join(Document, Document.institution_id == Institution.id)
        .join(DocumentFragment, DocumentFragment.document_id == Document.id)
        .where(DocumentFragment.is_current, Document.source_type == "web_page", *student_visible())
        .where(*where)
        .order_by(Institution.code, Document.source_uri, DocumentFragment.position)
    )
    first: dict = {}
    for code, document, fragment in rows:
        first.setdefault(document.id, (code, document, fragment))
    return [
        (
            code,
            Passage(
                fragment.id,
                document.id,
                document.title,
                fragment.document_version,
                fragment.page_number,
                fragment.section_title,
                fragment.content,
                1.0,
                None,
                document.source_uri,
            ),
        )
        for code, document, fragment in first.values()
    ]


def programmes(session: Session) -> list[Programme]:
    found: dict[tuple[str, str, str], Programme] = {}
    for school, passage in _passages(session):
        if not is_programme_title(passage.document_title):
            continue
        name = _name(passage.document_title)
        level = _level(passage.document_title, passage.source_url or "")
        key = (school, level, plain(name))
        # Two pages of one programme: the fuller title is kept.
        if key not in found or len(passage.document_title) > len(found[key].passage.document_title):
            found[key] = Programme(school, level, name, passage)
    order = list(LEVEL_NAMES)
    return sorted(found.values(), key=lambda p: (p.school, order.index(p.level), p.name))


def _grouped(items: list[Programme]) -> tuple[list[str], list[Passage]]:
    lines: list[str] = []
    sources: list[Passage] = []
    heading = None
    for item in items:
        if heading != (item.school, item.level):
            heading = (item.school, item.level)
            lines.append(f"{item.school} · {LEVEL_NAMES[item.level]} :")
        sources.append(item.passage)
        lines.append(f"- {item.name} [{len(sources)}]")
    return lines, sources


def programme_list(
    session: Session, subject: str | None, level: str | None, codes: list[str], language: str
) -> tuple[str, list[Passage]] | None:
    items = [
        p
        for p in programmes(session)
        if (not codes or p.school in codes)
        and (not level or p.level == level)
        and (not subject or in_field(p.passage.document_title, subject))
    ]
    if not items:
        return None
    lines, sources = _grouped(items)
    return "\n".join([PROGRAMMES_LEAD[language], *lines]), sources


def overview(session: Session, language: str) -> tuple[str, list[Passage]] | None:
    """The two schools side by side: how many programmes of each level, and examples."""
    items = programmes(session)
    if len({p.school for p in items}) < 2:
        return None
    lines: list[str] = []
    sources: list[Passage] = []
    for school in sorted({p.school for p in items}):
        mine = [p for p in items if p.school == school]
        lines.append(f"{school} :")
        for level, label in LEVEL_NAMES.items():
            here = [p for p in mine if p.level == level]
            if not here:
                continue
            examples = []
            for item in here[:2]:
                sources.append(item.passage)
                examples.append(f"{item.name} [{len(sources)}]")
            more = "…" if len(here) > 2 else ""
            lines.append(f"- {label} ({len(here)}) : {', '.join(examples)}{more}")
    return "\n".join([PROGRAMMES_LEAD[language], *lines]), sources


def admission(
    session: Session, subject: str | None, level: str | None, codes: list[str], language: str
) -> tuple[str, list[Passage]] | None:
    """Conditions of the catalogue records that match; None when no record clearly does."""
    if not subject and level != "prepa":
        return None
    today = date.today()
    query = (
        select(Institution.code, Program)
        .join(Program, Program.institution_id == Institution.id)
        .where(
            offered(Program),
            Program.admission_status == "published",
            Program.admission_is_demo.is_(False),
            Program.prerequisites.is_not(None),
            Program.admission_valid_from <= today,
            or_(Program.admission_valid_until.is_(None), Program.admission_valid_until >= today),
        )
        .order_by(Institution.code, Program.name)
    )
    if level:
        query = query.where(Program.type == level)
    matched = [
        (code, program)
        for code, program in session.execute(query)
        if (not codes or code in codes)
        and (level == "prepa" or in_field(program.name, subject or ""))
    ]
    if not matched:
        return None
    cite = _citer(session)
    lines, sources = [ADMISSION_LEAD[language]], []
    for code, program in matched:
        text = f"{code} · {program.name} : {program.prerequisites}"
        number = cite(
            sources, code, program.admission_source_url, program, program.admission_verified_on
        )
        lines.append(f"- {text} [{number}]")
    return "\n".join(lines), sources


def _citer(session: Session):
    """Numbers the source of a record. Only the school's own public address becomes a link."""
    pages: dict[str, Passage] = {}
    hosts: set[tuple[str, str]] = set()
    for code, page in _passages(session):
        pages[page.source_url] = page
        hosts.add((code, urlsplit(page.source_url).hostname))
    for code, website in session.execute(select(Institution.code, Institution.website)):
        if website:
            hosts.add((code, urlsplit(website).hostname))

    def cite(sources: list, code: str, url: str, program: Program, verified: date) -> int:
        address = urlsplit(url or "")
        public = address.scheme in ("http", "https") and (code, address.hostname) in hosts
        source = pages.get(url) or Passage(
            None,
            None,
            f"Catalogue officiel {code} · {program.name} (vérifié le {verified:%d/%m/%Y})",
            0,
            None,
            None,
            program.name,
            1.0,
            None,
            url if public else None,
        )
        if source not in sources:
            sources.append(source)
        return sources.index(source) + 1

    return cite


def fees(
    session: Session,
    subject: str | None,
    level: str | None,
    codes: list[str],
    language: str,
) -> tuple[str, list[Passage]] | None:
    """Published, verified, current and real amounts of the latest academic year, else None."""
    if not subject and level != "prepa":
        return None
    today = date.today()
    query = (
        select(Institution.code, Program, ProgramFee)
        .join(Program, Program.institution_id == Institution.id)
        .join(ProgramFee, ProgramFee.program_id == Program.id)
        .where(
            offered(Program),
            ProgramFee.status == "published",
            ProgramFee.is_demo.is_(False),
            ProgramFee.source_url.is_not(None),
            ProgramFee.verified_on.is_not(None),
            ProgramFee.valid_from <= today,
            or_(ProgramFee.valid_until.is_(None), ProgramFee.valid_until >= today),
        )
        .order_by(Institution.code, Program.name, ProgramFee.academic_year.desc(), ProgramFee.label)
    )
    if level:
        query = query.where(Program.type == level)
    cite = _citer(session)
    lines, sources, latest = [FEES_LEAD[language]], [], {}
    for code, program, fee in session.execute(query):
        if (codes and code not in codes) or not (
            level == "prepa" or in_field(program.name, subject or "")
        ):
            continue
        if fee.academic_year != latest.setdefault(program.id, fee.academic_year):
            continue
        number = cite(sources, code, fee.source_url, program, fee.verified_on)
        terms = f" — {fee.payment_terms}" if fee.payment_terms else ""
        lines.append(
            f"- {code} · {program.name} — {fee.label} : {fee.amount.normalize():f} {fee.currency}"
            f" ({fee.academic_year}){terms} [{number}]"
        )
    return ("\n".join(lines), sources) if sources else None


_FEE_LABELS = re.compile(r"Frais (national|international)\s*:?\s*(\d[^*«]{0,25}?mois)")
_FEE_NOTE = re.compile(r"«\s*((?:Les frais indiqués|Un droit d.inscription)[^«»]*?)\s*»")
_PAGE_CONTACT = re.compile(r"\bContact\s+([\w.+-]+@[\w-]+(?:\.[\w-]+)+)")
# With the country prefix, or written "74 248 222" as on the ISB contact page.
_PHONE = re.compile(
    r"(?:\(?\+\s?216\)?)[\s.]?\d{2}(?:[\s.]?\d{2,3}){2,3}|(?<![\d+] )\b[2579]\d \d{3} \d{3}\b"
)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def _whole_page(session: Session, document_id, headings: bool = False) -> str:
    """Every current fragment: a condition often sits in another one than its figure."""
    parts = session.scalars(
        select(
            func.concat_ws(" ", DocumentFragment.section_title, DocumentFragment.content)
            if headings
            else DocumentFragment.content
        )
        .where(DocumentFragment.document_id == document_id, DocumentFragment.is_current)
        .order_by(DocumentFragment.position)
    )
    return " ".join(" ".join(parts).split())


def _programme_pages(session: Session, subject: str, level: str | None, codes: list[str]):
    for item in programmes(session):
        if (
            (not codes or item.school in codes)
            and (not level or item.level == level)
            and in_field(item.name, subject)
        ):
            yield item, _whole_page(session, item.passage.document_id)


def page_fees(
    session: Session,
    subject: str | None,
    level: str | None,
    codes: list[str],
    language: str,
) -> tuple[str, list[Passage]] | None:
    """The labelled fee block of each programme page, quoted with the page's own conditions."""
    if not subject:
        return None
    lines, sources = [PAGE_FEES_LEAD[language]], []
    notes: dict[str, str] = {}  # each condition with the pages that state it
    for item, text in _programme_pages(session, subject, level, codes):
        found = dict(_FEE_LABELS.findall(text))
        if not found:
            continue
        sources.append(item.passage)
        amounts = " ; ".join(f"Frais {who} : {value}" for who, value in found.items())
        lines.append(f"- {item.school} · {item.name} — {amounts} [{len(sources)}]")
        for note in dict.fromkeys(_FEE_NOTE.findall(text)):
            notes[note] = notes.get(note, "") + f"[{len(sources)}]"
    if not sources:
        return None
    lines += [f"« {note} » {pages}" for note, pages in notes.items()]
    lines.append(PAGE_FEES_NOTE[language])
    return "\n".join(lines), sources


_STREET = re.compile(r"Route [^·|*@]{3,60}?Sfax(?:, Tunisie)?")


def _addresses(text: str) -> list[str]:
    """Each street once, in its longest wording on the page."""
    found: dict[str, str] = {}
    for address in _STREET.findall(text):
        street = re.sub(r"(?i)^route (?:de )?", "", address).split()[0].lower()
        found[street] = max(found.get(street, ""), address, key=len)
    return list(found.values())


def contact_note(session: Session, document_ids: list, language: str) -> str:
    """Confirmed only when the institution's confirmation is recorded for every cited page."""
    dates = session.scalars(
        select(Document.institution_confirmed_on).where(Document.id.in_(document_ids))
    ).all()
    if dates and all(dates):
        return CONTACT_CONFIRMED_NOTE[language].format(f"{min(dates):%d/%m/%Y}")
    return CONTACT_PENDING_NOTE[language]


def contacts(
    session: Session, subject: str | None, codes: list[str], language: str
) -> tuple[str, list[Passage]] | None:
    """A programme's own address, else the phone and e-mail of a published contact page."""
    lines, sources = [CONTACT_LEAD[language]], []
    if subject:
        for item, text in _programme_pages(session, subject, None, codes):
            if found := _PAGE_CONTACT.search(text):
                sources.append(item.passage)
                lines.append(f"- {item.school} · {item.name} : {found[1]} [{len(sources)}]")
    several = False  # a page with more than one number and no word on which is for what
    if not sources:
        for code, page in _passages(session, Document.source_uri.ilike("%/contact%")):
            if codes and code not in codes:
                continue
            text = _whole_page(session, page.document_id, headings=True)
            phones = list(dict.fromkeys(_PHONE.findall(text)))
            several = several or len(phones) > 1
            values = dict.fromkeys(
                phones
                + [m for m in _EMAIL.findall(text) if not m.endswith("example.com")]
                + _addresses(text)
            )
            if values:
                sources.append(page)
                lines.append(f"- {code} : {' · '.join(values)} [{len(sources)}]")
        if several:
            lines.append(SEVERAL_NUMBERS_NOTE[language])
        if sources:
            lines.append(contact_note(session, [p.document_id for p in sources], language))
    return ("\n".join(lines), sources) if sources else None
