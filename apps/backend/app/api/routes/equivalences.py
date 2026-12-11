"""SA-70 — Equivalence request of the candidate (story SA-69).

The candidate opens a request, uploads their transcripts and subject descriptions (PDF), the
subjects found are extracted by the model, then the candidate corrects them and submits.
Reserved to candidate accounts; another candidate's request answers 404 so that its existence
is not revealed (SA-5). A submitted request can no longer change (409).
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status

from app.api.security import Principal, SettingsDep, require_roles
from app.core.db import SessionDep
from app.models import EquivalenceCourse, EquivalenceFile, EquivalenceRequest
from app.schemas.equivalences import (
    CourseIn,
    CourseOut,
    CourseUpdate,
    EquivalenceIn,
    EquivalenceOut,
    FileKind,
)
from app.services import equivalences as service
from app.services.document_storage import InvalidDocumentError

router = APIRouter(prefix="/equivalences", tags=["equivalences"])

CandidateDep = Annotated[Principal, Depends(require_roles("candidate"))]
PdfFile = Annotated[
    UploadFile, File(description="Relevé de notes ou descriptif des matières (PDF)")
]


def _own(session: SessionDep, principal: CandidateDep, request_id: uuid.UUID) -> EquivalenceRequest:
    request = service.get_request(session, principal, request_id)
    if request is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dossier introuvable")
    return request


OwnRequestDep = Annotated[EquivalenceRequest, Depends(_own)]


def _file(session: SessionDep, request: OwnRequestDep, file_id: uuid.UUID) -> EquivalenceFile:
    item = service.get_file(session, request, file_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fichier introuvable")
    return item


def _course(session: SessionDep, request: OwnRequestDep, course_id: uuid.UUID) -> EquivalenceCourse:
    course = service.get_course(session, request, course_id)
    if course is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Matière introuvable")
    return course


FileDep = Annotated[EquivalenceFile, Depends(_file)]
CourseDep = Annotated[EquivalenceCourse, Depends(_course)]


def _out(session: SessionDep, request: EquivalenceRequest) -> EquivalenceOut:
    return EquivalenceOut.model_validate(service.view(session, request), from_attributes=True)


@router.get("")
def list_my_requests(session: SessionDep, principal: CandidateDep) -> list[EquivalenceOut]:
    """The candidate's requests, the most recent first."""
    return [_out(session, item) for item in service.list_requests(session, principal)]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_request(
    body: EquivalenceIn, session: SessionDep, principal: CandidateDep
) -> EquivalenceOut:
    """Opens the request (one draft at a time). The target must be an engineering programme."""
    values = body.model_dump(exclude_unset=True)
    return _out(session, service.create_request(session, principal, values))


@router.get("/{request_id}")
def read_request(request: OwnRequestDep, session: SessionDep) -> EquivalenceOut:
    """The request, its files with their extraction state, and the subjects found."""
    return _out(session, request)


@router.patch("/{request_id}")
def update_request(
    body: EquivalenceIn, request: OwnRequestDep, session: SessionDep
) -> EquivalenceOut:
    values = body.model_dump(exclude_unset=True)
    return _out(session, service.update_request(session, request, values))


@router.post("/{request_id}/files", status_code=status.HTTP_201_CREATED)
async def upload_file(
    request: OwnRequestDep,
    session: SessionDep,
    settings: SettingsDep,
    file: PdfFile,
    kind: Annotated[FileKind, Form()],
) -> EquivalenceOut:
    """Stores the PDF, then extracts its subjects (it may take a minute with the local model).

    A failed extraction does not fail the upload: the file says why, the candidate can retry
    with /extract or enter the subjects by hand.
    """
    try:
        item = service.add_file(
            session, settings, request, upload=file.file, filename=file.filename or "", kind=kind
        )
    except InvalidDocumentError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from None
    await service.run_extraction(session, settings, request, item)
    return _out(session, request)


@router.post("/{request_id}/files/{file_id}/extract")
async def extract_again(
    request: OwnRequestDep, item: FileDep, session: SessionDep, settings: SettingsDep
) -> EquivalenceOut:
    """Runs the extraction again; the subjects the candidate corrected are kept."""
    await service.run_extraction(session, settings, request, item)
    return _out(session, request)


@router.delete("/{request_id}/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_file(
    request: OwnRequestDep, item: FileDep, session: SessionDep, settings: SettingsDep
) -> Response:
    service.remove_file(session, settings, request, item)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{request_id}/courses", status_code=status.HTTP_201_CREATED)
def add_course(body: CourseIn, request: OwnRequestDep, session: SessionDep) -> CourseOut:
    """A subject the extraction missed."""
    course = service.add_course(session, request, body.model_dump(exclude_unset=True))
    return CourseOut.model_validate(course)


@router.patch("/{request_id}/courses/{course_id}")
def correct_course(
    body: CourseUpdate, request: OwnRequestDep, course: CourseDep, session: SessionDep
) -> CourseOut:
    """Corrects the fields sent; the values found by the extraction stay visible."""
    values = body.model_dump(exclude_unset=True)
    return CourseOut.model_validate(service.update_course(session, request, course, values))


@router.delete("/{request_id}/courses/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_course(request: OwnRequestDep, course: CourseDep, session: SessionDep) -> Response:
    service.remove_course(session, request, course)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{request_id}/submit")
def submit_request(request: OwnRequestDep, session: SessionDep) -> EquivalenceOut:
    """Checks the target programme, the transcript and the subjects, then locks the request."""
    return _out(session, service.submit(session, request))
