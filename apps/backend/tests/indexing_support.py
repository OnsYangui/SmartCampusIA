"""Helpers of the indexing tests (SA-43 to SA-46): tiny PDFs, a fake embedder, queued documents."""

import hashlib
import math
import re
import uuid
import zlib
from collections.abc import Callable, Sequence
from pathlib import Path

from sqlalchemy import Connection
from sqlalchemy.orm import Session

from app.models.documents import EMBEDDING_DIMENSION
from tests.factories import insert


def make_pdf(pages: Sequence[Sequence[str]]) -> bytes:
    """A valid PDF with one text line per entry ("" gives an empty line), Helvetica, cp1252."""
    objects: list[bytes] = []
    page_ids = [4 + 2 * i for i in range(len(pages))]
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{i} 0 R" for i in page_ids).encode()
    objects.append(b"<< /Type /Pages /Kids [" + kids + b"] /Count %d >>" % len(pages))
    objects.append(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    )
    for index, lines in enumerate(pages):
        stream = b""
        for row, line in enumerate(lines):
            escaped = (line or " ").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            y = 800 - 14 * row
            stream += b"BT /F1 11 Tf 40 %d Td (" % y + escaped.encode("cp1252") + b") Tj ET\n"
        objects.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>" % (page_ids[index] + 1)
        )
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"endstream")
    out = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        xref,
    )
    return out


def fake_vector(text: str) -> list[float]:
    """Deterministic bag of words: texts sharing words are close, like a real model roughly."""
    vector = [0.0] * EMBEDDING_DIMENSION
    for word in re.findall(r"\w+", text.lower()):
        vector[zlib.crc32(word.encode()) % EMBEDDING_DIMENSION] += 1.0
    norm = math.sqrt(sum(x * x for x in vector)) or 1.0
    vector = [x / norm for x in vector]
    if not any(vector):
        vector[0] = 1.0
    return vector


class FakeEmbedder:
    model = "fake-bge-m3"

    def __init__(self, before: Callable[[], None] | None = None) -> None:
        self.calls: list[list[str]] = []
        self._before = before

    def __call__(self, texts: Sequence[str]) -> list[list[float]]:
        if self._before:
            self._before()
        self.calls.append(list(texts))
        return [fake_vector(text) for text in texts]

    @property
    def texts(self) -> list[str]:
        return [text for call in self.calls for text in call]


def session_factory(conn: Connection) -> Callable[[], Session]:
    """Sessions whose commits stay inside the test's rolled-back transaction."""
    return lambda: Session(bind=conn, join_transaction_mode="create_savepoint")


def store(root: Path, institution: uuid.UUID, content: bytes) -> tuple[str, str]:
    source_uri = f"{institution}/{uuid.uuid4()}.pdf"
    (root / str(institution)).mkdir(parents=True, exist_ok=True)
    (root / source_uri).write_bytes(content)
    return source_uri, hashlib.sha256(content).hexdigest()


def queued_document(
    conn: Connection,
    root: Path,
    institution: uuid.UUID,
    uploader: uuid.UUID,
    content: bytes,
    *,
    title: str = "Guide d'admission",
    program: uuid.UUID | None = None,
) -> uuid.UUID:
    """A document whose first synchronisation waits in the queue, as after POST /documents."""
    source_uri, digest = store(root, institution, content)
    document = insert(
        conn,
        "documents",
        institution_id=institution,
        program_id=program,
        title=title,
        source_type="pdf",
        source_uri=source_uri,
        content_hash=digest,
        uploaded_by=uploader,
    )
    queue(conn, document, 1)
    return document


def queue(conn: Connection, document: uuid.UUID, version: int, trigger: str = "upload") -> None:
    insert(
        conn,
        "document_syncs",
        document_id=document,
        document_version=version,
        trigger_type=trigger,
        status="pending",
        embedding_model="bge-m3",
    )
