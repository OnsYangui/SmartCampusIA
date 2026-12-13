from datetime import date
from typing import Annotated

from pydantic import Field, field_validator
from sqlalchemy.orm import Session

from app.agents.tools.admission import admission_for
from app.agents.tools.fees import FeeArguments, fees_for
from app.agents.tools.programs import (
    CatalogueResult,
    Section,
    programme_passage,
    resolve_program,
    resolved,
)


class ConsultationArguments(FeeArguments):
    sections: Annotated[tuple[Section, ...], Field(min_length=2, max_length=3)]

    @field_validator("sections")
    @classmethod
    def canonical_sections(cls, sections: tuple[Section, ...]) -> tuple[Section, ...]:
        if len(set(sections)) != len(sections):
            raise ValueError("Les rubriques doivent être distinctes.")
        return tuple(sorted(sections))


def consult_program(session: Session, args: ConsultationArguments) -> CatalogueResult:
    """Several projections of one resolved programme, reserved as one registry call."""
    program = resolve_program(session, args.program_query, args.institution_code)
    if isinstance(program, CatalogueResult):
        return program
    today = date.today()
    admission = admission_for(program, today) if "admission" in args.sections else None
    fees = (
        fees_for(session, program, today, args.academic_year) if "fees" in args.sections else None
    )
    passages = [programme_passage(program)] if "program" in args.sections else []
    missing = []
    for result in (admission, fees):
        if result:
            passages.extend(result.passages)
            missing.extend(result.missing)
    return CatalogueResult(
        status="verified" if passages else "unavailable",
        program=resolved(program),
        evidence=passages[0] if passages else None,
        additional=tuple(passages[1:]),
        missing=tuple(missing),
        admission_missing_reason=admission.admission_missing_reason if admission else None,
        fees=fees.fees if fees else (),
        admission_average=admission.admission_average if admission else None,
        conflicts=fees.conflicts if fees else (),
        truncated=fees.truncated if fees else False,
    )
