import re
import unicodedata
from datetime import date
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy.orm import Session

from app.services import catalog
from app.services.retrieval import Passage


class AdmissionArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    program_query: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
    ]
    institution_code: Annotated[str, StringConstraints(pattern=r"^[A-Z0-9-]{1,10}$")] | None = None


class ProgramChoice(BaseModel):
    code: str
    name: str
    institution_code: str


class ResolvedProgram(ProgramChoice):
    id: UUID


class AdmissionResult(BaseModel):
    status: Literal["verified", "not_published", "no_data", "ambiguous", "not_found"]
    choices: tuple[ProgramChoice, ...] = ()
    program: ResolvedProgram | None = None
    evidence: Passage | None = None


def _words(value: str) -> tuple[str, ...]:
    folded = unicodedata.normalize("NFKD", value.casefold())
    plain = "".join(char for char in folded if not unicodedata.combining(char))
    return tuple(re.findall(r"[^\W_]+", plain))


def get_admission_requirements(session: Session, args: AdmissionArguments) -> AdmissionResult:
    query = _words(args.program_query)
    if not query:
        return AdmissionResult(status="not_found")
    filters = catalog.ProgramFilters(institution=args.institution_code)
    programs = session.scalars(catalog.programs_query(filters))
    exact, partial = [], []
    significant = set(query) - {"de", "en", "du", "des", "la", "le", "the", "in"}
    for program in programs:
        aliases = (_words(program.code), _words(program.name))
        if query in aliases:
            exact.append(program)
        elif significant and any(
            significant <= set(words) for words in (*aliases, _words(program.field or ""))
        ):
            partial.append(program)
    matches = exact or partial
    if not matches:
        return AdmissionResult(status="not_found")
    if len(exact) != 1:
        return AdmissionResult(
            status="ambiguous",
            choices=tuple(
                ProgramChoice(code=p.code, name=p.name, institution_code=p.institution.code)
                for p in matches[:5]
            ),
        )

    program = exact[0]
    resolved = ResolvedProgram(
        id=program.id,
        code=program.code,
        name=program.name,
        institution_code=program.institution.code,
    )
    requirements = catalog.published_requirements(program, date.today())
    if requirements is None or program.admission_is_demo:
        return AdmissionResult(status="not_published", program=resolved)
    facts = []
    if requirements.bac_sections:
        facts.append(f"Sections du bac : {', '.join(requirements.bac_sections)}")
    if requirements.min_bac_average is not None:
        facts.append(f"Moyenne minimale au bac : {requirements.min_bac_average:g}/20")
    if requirements.prerequisites and requirements.prerequisites.strip():
        facts.append(f"Prérequis : {requirements.prerequisites.strip()}")
    if not facts:
        return AdmissionResult(status="no_data", program=resolved)

    title = f"Catalogue officiel {program.institution.code} · {program.name}"
    if requirements.verified_on is not None:
        title += f" (vérifié le {requirements.verified_on:%d/%m/%Y})"
    dates = []
    if requirements.valid_from is not None:
        dates.append(f"à partir du {requirements.valid_from:%d/%m/%Y}")
    if requirements.valid_until is not None:
        dates.append(f"jusqu’au {requirements.valid_until:%d/%m/%Y}")
    source_url = requirements.source_url
    address = urlsplit(source_url or "")
    if address.scheme not in ("http", "https") or not address.hostname:
        source_url = None
    return AdmissionResult(
        status="verified",
        program=resolved,
        evidence=Passage(
            fragment_id=None,
            document_id=None,
            document_title=title,
            document_version=0,
            page_number=None,
            section_title=f"Conditions publiées {' '.join(dates)}".strip(),
            content="\n".join(facts),
            score=1.0,
            similarity=None,
            source_url=source_url,
        ),
    )
