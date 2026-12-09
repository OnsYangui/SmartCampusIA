import re
import unicodedata
from datetime import date
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy.orm import Session

from app.models import Program
from app.schemas.catalog import FeeOut, ProgramSummary, ProgramType
from app.services import catalog
from app.services.retrieval import Passage

Section = Literal["program", "admission", "fees"]
ProgramQuery = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
InstitutionCode = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9-]{1,10}$")]


class ProgramArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    program_query: ProgramQuery
    institution_code: InstitutionCode | None = None


class SearchArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    program_query: ProgramQuery | None = None
    institution_code: InstitutionCode | None = None
    browse: bool = False
    program_type: ProgramType | None = None


class ProgramChoice(BaseModel):
    code: str
    name: str
    institution_code: str


class ResolvedProgram(ProgramChoice):
    id: UUID


class CatalogueResult(BaseModel):
    status: Literal["verified", "unavailable", "ambiguous", "not_found"]
    choices: tuple[ProgramChoice, ...] = ()
    program: ResolvedProgram | None = None
    evidence: Passage | None = None
    additional: tuple[Passage, ...] = ()
    missing: tuple[Section, ...] = ()
    fees: tuple[FeeOut, ...] = ()
    admission_average: str | None = None
    conflicts: tuple[Passage, ...] = ()
    truncated: bool = False

    @property
    def passages(self) -> tuple[Passage, ...]:
        return (self.evidence, *self.additional) if self.evidence else self.additional


def words(value: str) -> tuple[str, ...]:
    folded = unicodedata.normalize("NFKD", value.casefold())
    plain = "".join(char for char in folded if not unicodedata.combining(char))
    return tuple(re.findall(r"[^\W_]+", plain))


def resolved(program: Program) -> ResolvedProgram:
    return ResolvedProgram(
        id=program.id,
        code=program.code,
        name=program.name,
        institution_code=program.institution.code,
    )


def resolve_program(
    session: Session, query_text: str, institution_code: str | None
) -> Program | CatalogueResult:
    query = words(query_text)
    if not query:
        return CatalogueResult(status="not_found")
    filters = catalog.ProgramFilters(institution=institution_code)
    exact, partial = [], []
    significant = set(query) - {"de", "en", "du", "des", "la", "le", "the", "in"}
    for program in session.scalars(catalog.programs_query(filters)):
        aliases = (words(program.code), words(program.name))
        if query in aliases:
            exact.append(program)
        elif significant and any(
            significant <= set(candidate) for candidate in (*aliases, words(program.field or ""))
        ):
            partial.append(program)
    if len(exact) == 1:
        return exact[0]
    matches = exact or partial
    if not matches:
        return CatalogueResult(status="not_found")
    return CatalogueResult(
        status="ambiguous", choices=tuple(resolved(program) for program in matches[:5])
    )


def catalogue_passage(
    program: Program,
    section: str,
    content: str,
    *,
    url: str | None = None,
    verified: date | None = None,
    start: date | None = None,
    end: date | None = None,
) -> Passage:
    title = f"Catalogue officiel {program.institution.code} · {program.name}"
    if verified is not None:
        title += f" (vérifié le {verified:%d/%m/%Y})"
    if start is not None:
        section += f" à partir du {start:%d/%m/%Y}"
    if end is not None:
        section += f" jusqu’au {end:%d/%m/%Y}"
    try:
        address = urlsplit(url or "")
        public_url = url if address.scheme in {"http", "https"} and address.hostname else None
    except ValueError:
        public_url = None
    return Passage(None, None, title, 0, None, section, content, 1.0, None, public_url)


def programme_passage(program: Program, *, include_careers: bool = False) -> Passage:
    summary = ProgramSummary.model_validate(program)
    facts = [
        f"Formation : {summary.name} ({summary.code})",
        f"Établissement : {summary.institution.name} ({summary.institution.code})",
        f"Type : {summary.type}",
        f"Durée : {summary.duration_years} an(s)",
    ]
    if summary.field:
        facts.append(f"Domaine : {summary.field}")
    if include_careers and program.career_outcomes:
        facts.append(f"Débouchés publiés : {program.career_outcomes}")
    if program.description:
        facts.append(program.description)
    # Programme records have no per-record external URL or verified_on timestamp.
    return catalogue_passage(
        program,
        "Formation publiée",
        "\n".join(facts),
        start=program.valid_from,
        end=program.valid_until,
    )


def search_programs(session: Session, args: SearchArguments) -> CatalogueResult:
    if args.program_query and not args.browse:
        found = resolve_program(session, args.program_query, args.institution_code)
        if isinstance(found, CatalogueResult):
            return found
        return CatalogueResult(
            status="verified", program=resolved(found), evidence=programme_passage(found)
        )
    filters = catalog.ProgramFilters(
        institution=args.institution_code, q=args.program_query, type=args.program_type
    )
    rows, total = published_programmes(session, filters)
    if not rows:
        return CatalogueResult(status="not_found")
    first, *rest = map(programme_passage, rows)
    return CatalogueResult(
        status="verified",
        program=resolved(rows[0]) if total == 1 else None,
        evidence=first,
        additional=tuple(rest),
        truncated=total > len(rows),
    )


def published_programmes(
    session: Session, filters: catalog.ProgramFilters
) -> tuple[list[Program], int]:
    return catalog.list_programs(session, filters, offset=0, limit=5)
