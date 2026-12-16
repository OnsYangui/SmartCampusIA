"""SA-70 — Equivalence request of the candidate: files, extraction, corrections, submission.

The candidate keeps one draft. Each PDF they upload (transcript or subject description) is
stored privately, then read by `equivalence_extraction`; the subjects found are added to the
request. A subject already found in another file is completed rather than repeated (a
description adds the contents and hours to the subject of the transcript). The candidate then
corrects, adds or removes subjects and submits: the request is locked for SA-71 and SA-72.
"""

import logging
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, BinaryIO

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.errors import ConflictError, IncompleteError
from app.core.security import Principal
from app.models import (
    Candidate,
    Consent,
    EquivalenceCourse,
    EquivalenceFile,
    EquivalenceReport,
    EquivalenceRequest,
    Program,
)
from app.services import document_storage
from app.services.applications import _candidate as candidate_of
from app.services.catalog import get_active_program
from app.services.chat import LLMResponseError, LLMTimeoutError, LLMUnavailableError
from app.services.equivalence_extraction import ExtractedCourse, course_key, extract_courses
from app.services.llm_gate import Busy
from app.services.text_extraction import ExtractionError

DRAFT = "draft"
logger = logging.getLogger(__name__)

SUBMITTED = "submitted"
COURSE_FIELDS = (
    "name",
    "code",
    "study_year",
    "semester",
    "credits",
    "hours",
    "grade",
    "grade_scale",
    "description",
)
MODEL_FAILED = (
    "Le modèle IA n'a pas pu lire ce fichier pour le moment. Relancez l'extraction plus tard "
    "ou saisissez vos matières."
)


# --- Request ------------------------------------------------------------------------------


def list_requests(session: Session, principal: Principal) -> list[EquivalenceRequest]:
    return list(
        session.scalars(
            select(EquivalenceRequest)
            .join(Candidate, Candidate.id == EquivalenceRequest.candidate_id)
            .where(Candidate.user_id == principal.user_id)
            .order_by(EquivalenceRequest.created_at.desc())
        )
    )


def get_request(
    session: Session, principal: Principal, request_id: uuid.UUID
) -> EquivalenceRequest | None:
    """Only the candidate's own request: any other one is reported as missing (404)."""
    return session.scalar(
        select(EquivalenceRequest)
        .join(Candidate, Candidate.id == EquivalenceRequest.candidate_id)
        .where(EquivalenceRequest.id == request_id, Candidate.user_id == principal.user_id)
    )


def _check_program(session: Session, values: dict[str, Any]) -> None:
    """SA-69: the subjects are compared with an engineering programme offered today."""
    program_id = values.get("target_program_id")
    if program_id is None:
        return
    program = get_active_program(session, program_id)
    if program is None or program.type != "ingenieur":
        raise IncompleteError(
            "Choisissez un cycle ingénieur proposé actuellement", ["target_program_id"]
        )


CONSENT_WITHDRAWN = (
    "Le consentement du candidat est retiré : ce dossier d'équivalence ne peut plus être modifié"
)


def require_active_consent(session: Session, candidate_id: uuid.UUID, *, lock: bool) -> None:
    """E3-B4a — Refuses (409) any write on the equivalence data of a candidate who withdrew.

    With `lock`, the candidate row is share-locked until the end of the transaction: the
    withdrawal locks it for update first thing, so it either has committed before this check
    (which then refuses) or waits for the caller's commit and redacts what was written.
    """
    if lock:
        session.execute(
            select(Candidate.id).where(Candidate.id == candidate_id).with_for_update(read=True)
        )
    withdrawn = session.scalar(
        select(Consent.id)
        .where(Consent.candidate_id == candidate_id, Consent.withdrawn_at.is_not(None))
        .limit(1)
    )
    if withdrawn is not None:
        session.rollback()  # releases the lock
        raise ConflictError(CONSENT_WITHDRAWN)


def _editable(request: EquivalenceRequest) -> None:
    if request.status != DRAFT:
        raise ConflictError("Le dossier est déjà soumis : il ne peut plus être modifié")


def create_request(
    session: Session, principal: Principal, values: dict[str, Any]
) -> EquivalenceRequest:
    _check_program(session, values)
    candidate = candidate_of(session, principal)
    if session.scalar(
        select(EquivalenceRequest.id).where(
            EquivalenceRequest.candidate_id == candidate.id, EquivalenceRequest.status == DRAFT
        )
    ):
        raise ConflictError("Un dossier d'équivalence est déjà en cours : complétez-le")
    request = EquivalenceRequest(candidate_id=candidate.id, **values)
    session.add(request)
    session.commit()
    return request


def update_request(
    session: Session, request: EquivalenceRequest, values: dict[str, Any]
) -> EquivalenceRequest:
    _editable(request)
    require_active_consent(session, request.candidate_id, lock=True)
    _check_program(session, values)
    for name, value in values.items():
        setattr(request, name, value)
    session.commit()
    return request


def files_of(session: Session, request: EquivalenceRequest) -> list[EquivalenceFile]:
    return list(
        session.scalars(
            select(EquivalenceFile)
            .where(EquivalenceFile.request_id == request.id)
            .order_by(EquivalenceFile.created_at, EquivalenceFile.id)
        )
    )


def courses_of(session: Session, request: EquivalenceRequest) -> list[EquivalenceCourse]:
    return list(
        session.scalars(
            select(EquivalenceCourse)
            .where(EquivalenceCourse.request_id == request.id)
            .order_by(EquivalenceCourse.position, EquivalenceCourse.created_at)
        )
    )


def missing_fields(session: Session, request: EquivalenceRequest) -> list[str]:
    """What the request still needs before it can be submitted."""
    files = files_of(session, request)
    missing = []
    if request.target_program_id is None:
        missing.append("target_program_id")
    if not any(item.kind == "transcript" for item in files):
        missing.append("transcript")
    if not session.scalar(
        select(EquivalenceCourse.id).where(EquivalenceCourse.request_id == request.id).limit(1)
    ):
        missing.append("courses")
    return missing


def view(session: Session, request: EquivalenceRequest) -> dict[str, Any]:
    program = session.get(Program, request.target_program_id) if request.target_program_id else None
    return {
        "id": request.id,
        "status": request.status,
        "target_program": program,
        "origin_institution": request.origin_institution,
        "origin_program": request.origin_program,
        "created_at": request.created_at,
        "updated_at": request.updated_at,
        "submitted_at": request.submitted_at,
        "files": files_of(session, request),
        "courses": courses_of(session, request),
        "missing_fields": missing_fields(session, request) if request.status == DRAFT else [],
        "report": _report_state(session, request),
    }


def _report_state(session: Session, request: EquivalenceRequest) -> dict[str, Any] | None:
    """SA-72: the state of the report, once a pre-analysis has recorded it."""
    report = session.scalar(
        select(EquivalenceReport).where(EquivalenceReport.request_id == request.id)
    )
    if report is None:
        return None
    return {
        "status": report.status,
        "decided_at": report.decided_at,
        "comment": report.decision_comment,
    }


def submit(session: Session, request: EquivalenceRequest) -> EquivalenceRequest:
    _editable(request)
    require_active_consent(session, request.candidate_id, lock=True)
    missing = missing_fields(session, request)
    if missing:
        raise IncompleteError("Le dossier est incomplet", missing)
    _check_program(session, {"target_program_id": request.target_program_id})
    if any(item.extraction_status == "running" for item in files_of(session, request)):
        raise ConflictError("Une extraction est en cours : attendez qu'elle se termine")
    request.status = SUBMITTED
    request.submitted_at = datetime.now(UTC)
    session.commit()
    return request


# --- Files and extraction -----------------------------------------------------------------


def _path(settings: Settings, item: EquivalenceFile) -> Path:
    return settings.equivalences_dir / item.storage_uri


def get_file(
    session: Session, request: EquivalenceRequest, file_id: uuid.UUID
) -> EquivalenceFile | None:
    return session.scalar(
        select(EquivalenceFile).where(
            EquivalenceFile.id == file_id, EquivalenceFile.request_id == request.id
        )
    )


def add_file(
    session: Session,
    settings: Settings,
    request: EquivalenceRequest,
    *,
    upload: BinaryIO,
    filename: str,
    kind: str,
) -> EquivalenceFile:
    """Stores the PDF (checked like SA-42) in the candidate's private folder."""
    _editable(request)
    require_active_consent(session, request.candidate_id, lock=True)
    count = session.scalar(select(func.count()).where(EquivalenceFile.request_id == request.id))
    if count >= settings.equivalence_max_files:
        raise ConflictError(
            f"Un dossier contient au plus {settings.equivalence_max_files} fichiers"
        )
    stored = document_storage.save_pdf(
        upload, settings.equivalences_dir, request.candidate_id, settings.equivalence_max_bytes
    )
    item = EquivalenceFile(
        request_id=request.id,
        kind=kind,
        original_name=(filename or "document.pdf")[:255],
        storage_uri=stored.source_uri,
        content_hash=stored.content_hash,
        size_bytes=stored.size,
    )
    session.add(item)
    session.commit()
    return item


def _next_position(session: Session, request: EquivalenceRequest) -> int:
    last = session.scalar(
        select(func.max(EquivalenceCourse.position)).where(
            EquivalenceCourse.request_id == request.id
        )
    )
    return 0 if last is None else last + 1


def _merge(
    session: Session,
    request: EquivalenceRequest,
    item: EquivalenceFile,
    found: list[ExtractedCourse],
) -> None:
    """Replaces what this file gave before; completes the subjects found in other files."""
    session.execute(
        delete(EquivalenceCourse).where(
            EquivalenceCourse.source_file_id == item.id, EquivalenceCourse.origin == "extracted"
        )
    )
    # A subject already listed (from another file, or corrected by the candidate) is completed:
    # only its empty values are filled, never the candidate's.
    others = {course_key(course.name): course for course in courses_of(session, request)}
    position = _next_position(session, request)
    for extracted in found:
        values = extracted.values()
        same = others.get(course_key(extracted.name))
        if same is not None:
            added = {
                name: getattr(extracted, name)
                for name in COURSE_FIELDS
                if getattr(same, name) is None and getattr(extracted, name) is not None
            }
            for name, value in added.items():
                setattr(same, name, value)
            same.extracted_values = (same.extracted_values or {}) | {
                name: values[name] for name in added
            }
            continue
        session.add(
            EquivalenceCourse(
                request_id=request.id,
                source_file_id=item.id,
                source_page=extracted.page,
                position=position,
                origin="extracted",
                extracted_values=values,
                **{name: getattr(extracted, name) for name in COURSE_FIELDS},
            )
        )
        position += 1


async def run_extraction(
    session: Session, settings: Settings, request: EquivalenceRequest, item: EquivalenceFile
) -> EquivalenceFile:
    """Reads the file and records its subjects; a failure is kept on the file, never raised.

    The database steps run in a worker thread, one at a time (the lock wait of the consent
    check must not freeze the event loop, as for the interview reports): the model is awaited
    between them, with no lock held.
    """
    try:
        await run_in_threadpool(_start_extraction, session, request, item)
        try:
            pages, found, unread = await extract_courses(settings, _path(settings, item), item.kind)
        except ExtractionError as error:
            result: tuple[Any, ...] = ("failed", str(error))
        except (LLMTimeoutError, LLMUnavailableError, LLMResponseError, Busy) as error:
            logger.warning("Extraction of equivalence file %s failed: %r", item.id, error)
            result = ("failed", MODEL_FAILED)
        else:
            result = ("succeeded", pages, found, unread)
        return await run_in_threadpool(_store_extraction, session, request, item, result)
    except BaseException:
        session.rollback()  # no transaction, so no lock, is left behind
        raise


def _start_extraction(session: Session, request: EquivalenceRequest, item: EquivalenceFile) -> None:
    _editable(request)
    require_active_consent(session, request.candidate_id, lock=False)  # no model call for nothing
    # Allowed even when "running": the way out if the server stopped during an extraction.
    item.extraction_status = "running"
    item.extraction_error = None
    session.commit()


def _store_extraction(
    session: Session,
    request: EquivalenceRequest,
    item: EquivalenceFile,
    result: tuple[Any, ...],
) -> EquivalenceFile:
    require_active_consent(session, request.candidate_id, lock=True)
    if result[0] == "failed":
        item.extraction_status, item.extraction_error = "failed", result[1]
    else:
        _, pages, found, unread = result
        _merge(session, request, item, found)
        item.page_count = pages
        item.extraction_status = "succeeded"
        item.extracted_at = datetime.now(UTC)
        if unread:
            listed = ", ".join(str(page) for page in unread)
            item.extraction_error = (
                f"Une partie du texte à partir de la page {listed} n'a pas pu être lue : "
                "vérifiez les matières et ajoutez celles qui manquent."
            )
        elif not found:
            item.extraction_error = "Aucune matière trouvée : ajoutez-les vous-même"
    session.commit()
    return item


def remove_file(
    session: Session, settings: Settings, request: EquivalenceRequest, item: EquivalenceFile
) -> None:
    """The subjects it gave go with it, except those the candidate corrected."""
    _editable(request)
    session.execute(
        delete(EquivalenceCourse).where(
            EquivalenceCourse.source_file_id == item.id, EquivalenceCourse.origin == "extracted"
        )
    )
    path = _path(settings, item)
    session.delete(item)
    session.commit()
    path.unlink(missing_ok=True)


# --- Subjects -----------------------------------------------------------------------------


def get_course(
    session: Session, request: EquivalenceRequest, course_id: uuid.UUID
) -> EquivalenceCourse | None:
    return session.scalar(
        select(EquivalenceCourse).where(
            EquivalenceCourse.id == course_id, EquivalenceCourse.request_id == request.id
        )
    )


def _check_grade(grade: Decimal | None, scale: Decimal | None) -> None:
    if grade is not None and scale is not None and grade > scale:
        raise IncompleteError("La note dépasse le barème", ["grade"])


def add_course(
    session: Session, request: EquivalenceRequest, values: dict[str, Any]
) -> EquivalenceCourse:
    _editable(request)
    require_active_consent(session, request.candidate_id, lock=True)
    _check_grade(values.get("grade"), values.get("grade_scale"))
    course = EquivalenceCourse(
        request_id=request.id,
        position=_next_position(session, request),
        origin="added",
        **values,
    )
    session.add(course)
    session.commit()
    return course


def update_course(
    session: Session, request: EquivalenceRequest, course: EquivalenceCourse, values: dict[str, Any]
) -> EquivalenceCourse:
    """The candidate's correction; the values found by the extraction stay in extracted_values."""
    _editable(request)
    require_active_consent(session, request.candidate_id, lock=True)
    merged = {name: values.get(name, getattr(course, name)) for name in ("grade", "grade_scale")}
    _check_grade(merged["grade"], merged["grade_scale"])
    for name, value in values.items():
        setattr(course, name, value)
    if values and course.origin == "extracted":
        course.origin = "corrected"
    session.commit()
    return course


def remove_course(session: Session, request: EquivalenceRequest, course: EquivalenceCourse) -> None:
    _editable(request)
    session.delete(course)
    session.commit()
