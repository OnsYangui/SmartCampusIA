from datetime import date

from sqlalchemy.orm import Session

from app.agents.tools.programs import (
    CatalogueResult,
    ProgramArguments,
    catalogue_passage,
    resolve_program,
    resolved,
)
from app.models import Program
from app.schemas.catalog import AdmissionRequirementsOut
from app.services import catalog


def published_admission(program: Program, today: date) -> catalog.Requirements | None:
    return None if program.admission_is_demo else catalog.published_requirements(program, today)


def admission_for(program: Program, today: date) -> CatalogueResult:
    return admission_result(program, published_admission(program, today))


def admission_result(program: Program, published: catalog.Requirements | None) -> CatalogueResult:
    target = resolved(program)
    if published is None:
        return CatalogueResult(
            status="unavailable",
            program=target,
            missing=("admission",),
            admission_missing_reason="not_published",
        )
    requirements = AdmissionRequirementsOut.from_requirements(published)
    facts = []
    if requirements.bac_sections:
        facts.append(f"Sections du bac : {', '.join(requirements.bac_sections)}")
    average = requirements.min_bac_average
    if average is not None:
        facts.append(f"Moyenne minimale au bac : {average:g}/20")
    if requirements.prerequisites and requirements.prerequisites.strip():
        facts.append(f"Prérequis : {requirements.prerequisites.strip()}")
    if not facts:
        return CatalogueResult(
            status="unavailable",
            program=target,
            missing=("admission",),
            admission_missing_reason="no_data",
        )
    return CatalogueResult(
        status="verified",
        program=target,
        evidence=catalogue_passage(
            program,
            "Conditions publiées",
            "\n".join(facts),
            url=requirements.source_url,
            verified=requirements.verified_on,
            start=requirements.valid_from,
            end=requirements.valid_until,
        ),
        admission_average=f"{average:g}" if average is not None else None,
    )


def get_admission_requirements(session: Session, args: ProgramArguments) -> CatalogueResult:
    program = resolve_program(session, args.program_query, args.institution_code)
    if isinstance(program, CatalogueResult):
        return program
    return admission_for(program, date.today())
