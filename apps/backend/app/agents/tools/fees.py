from datetime import date

from sqlalchemy.orm import Session

from app.agents.tools.programs import (
    CatalogueResult,
    ProgramArguments,
    catalogue_passage,
    resolve_program,
    resolved,
    words,
)
from app.models import Program
from app.schemas.catalog import AcademicYear, FeeOut
from app.services import catalog


class FeeArguments(ProgramArguments):
    academic_year: AcademicYear | None = None


def fees_for(
    session: Session, program: Program, today: date, academic_year: str | None
) -> CatalogueResult:
    target = resolved(program)
    rows = catalog.list_published_fees(session, program.id, today, academic_year)
    fees = tuple(
        FeeOut.model_validate(row)
        for row in rows
        if not row.is_demo
        and row.status == "published"
        and row.program_id == program.id
        and (academic_year is None or row.academic_year == academic_year)
        and row.valid_from is not None
        and row.valid_from <= today
        and (row.valid_until is None or today <= row.valid_until)
    )
    if not fees:
        return CatalogueResult(status="unavailable", program=target, missing=("fees",))

    passages = []
    grouped = {}
    for fee in fees:
        facts = [
            f"{fee.label} ({fee.academic_year}) : {fee.amount:f} {fee.currency}",
            fee.payment_terms or "Modalités de paiement non précisées.",
        ]
        passage = catalogue_passage(
            program,
            f"Tarif publié · {fee.academic_year}",
            "\n".join(facts),
            url=fee.source_url,
            verified=fee.verified_on,
            start=fee.valid_from,
            end=fee.valid_until,
        )
        key = (fee.academic_year, words(fee.label), fee.currency, words(fee.payment_terms or ""))
        grouped.setdefault(key, []).append((fee.amount, passage))
        passages.append(passage)
    conflicts = tuple(
        passage
        for group in grouped.values()
        if len({amount for amount, _ in group}) > 1
        for _, passage in group
    )
    return CatalogueResult(
        status="verified",
        program=target,
        evidence=passages[0],
        additional=tuple(passages[1:8]),
        fees=fees[:8],
        conflicts=conflicts[:8],
        truncated=len(passages) > 8,
    )


def get_program_fees(session: Session, args: FeeArguments) -> CatalogueResult:
    program = resolve_program(session, args.program_query, args.institution_code)
    if isinstance(program, CatalogueResult):
        return program
    return fees_for(session, program, date.today(), args.academic_year)
