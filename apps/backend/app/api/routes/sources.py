"""SA-55 — Opening the exact PDF version an answer cites."""

import re
import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, status
from fastapi.responses import FileResponse

from app.api.security import SettingsDep
from app.api.visitor import ChatOwnerDep
from app.core.db import SessionDep
from app.services.documents import indexed_file

router = APIRouter(prefix="/sources", tags=["sources"])


def document_link(prefix: str, document_id: uuid.UUID, version: int) -> str:
    """Address of the route below, as given in the citations of the chat."""
    return f"{prefix}/sources/{document_id}/versions/{version}/file"


@router.get("/{document_id}/versions/{version}/file", response_class=FileResponse)
def document_file(
    document_id: uuid.UUID,
    version: Annotated[int, Path(ge=1)],
    session: SessionDep,
    settings: SettingsDep,
    _visitor: ChatOwnerDep,
) -> FileResponse:
    """The PDF of an indexed version of an active document, for a visitor with a chat session.

    Files of versions not indexed, of archived documents or outside the storage folder: 404.
    """
    found = indexed_file(session, settings.documents_dir, document_id, version)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document introuvable")
    path, title = found
    name = re.sub(r"[^\w-]+", "-", title, flags=re.ASCII).strip("-")[:80] or "document"
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=f"{name}-v{version}.pdf",
        content_disposition_type="inline",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600"},
    )
