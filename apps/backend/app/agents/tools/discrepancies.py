import re
from collections.abc import Sequence
from decimal import Decimal

from app.agents.tools.programs import CatalogueResult, words
from app.services.retrieval import Passage

_MONEY = re.compile(r"(?<!\d)(\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)([.,]\d+)?\s*([A-Z]{3}|€)(?!\w)")
_MINIMUM = re.compile(r"moyenne minimale(?: au bac)?\s*[:=]?\s*(\d+(?:[.,]\d+)?)\s*/\s*20", re.I)
_DURATION = re.compile(r"dur[ée]e\s*[:=]?\s*(\d+)\s*an(?:s|née?s?)?\b", re.I)
_YEAR = re.compile(r"\d{4}\s*[-–/]\s*\d{4}")


def _has(text: str, phrase: str) -> bool:
    return f" {' '.join(words(phrase))} " in f" {' '.join(words(text))} "


def _number(whole: str, fraction: str | None = None) -> Decimal:
    return Decimal("".join(whole.split()).replace(",", ".") + (fraction or "").replace(",", "."))


def contradictory_documents(result: CatalogueResult, passages: Sequence[Passage]) -> list[Passage]:
    """Compare explicit values only when the document identifies the same item and period."""
    program = result.program
    if program is None:
        return []
    durations = {
        int(match[1])
        for passage in result.passages
        if (passage.section_title or "").startswith("Formation publiée")
        and (match := _DURATION.search(passage.content))
    }
    conflicts = []
    for passage in passages:
        text = f"{passage.document_title}\n{passage.section_title or ''}\n{passage.content}"
        if not (_has(text, program.name) or _has(text, program.code)):
            continue
        # Periods are compulsory for monetary comparisons. Other dated records are left
        # to human review instead of treating a historical requirement as a contradiction.
        if not _YEAR.search(text):
            if result.admission_average is not None and any(
                _number(match[1]) != Decimal(result.admission_average)
                for match in _MINIMUM.finditer(passage.content)
            ):
                conflicts.append(passage)
                continue
            if durations and any(
                int(match[1]) not in durations for match in _DURATION.finditer(passage.content)
            ):
                conflicts.append(passage)
                continue
        for line in passage.content.splitlines():
            amounts = list(_MONEY.finditer(line))
            if len(amounts) != 1:
                continue
            amount = amounts[0]
            if any(
                _has(line, fee.label)
                and _has(line, fee.academic_year)
                and fee.payment_terms
                and _has(line, fee.payment_terms)
                and ("EUR" if amount[3] == "€" else amount[3]) == fee.currency
                and _number(amount[1], amount[2]) != fee.amount
                for fee in result.fees
            ):
                conflicts.append(passage)
                break
    return conflicts
