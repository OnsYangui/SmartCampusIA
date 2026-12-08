"""SA-44 — Text of the official PDF documents, page by page.

Only PDF is accepted at upload (SA-42), so only PDF is read here. Scanned PDFs have no text
layer: they are refused with a clear message rather than guessed with OCR, which the
specifications do not require. Each page keeps its number so an answer can cite it.
"""

import logging
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PyPdfError

logger = logging.getLogger(__name__)

# Control characters except tab and line feed (they break the tsvector and the prompts).
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f​-‏‪-‮⁦-⁩]")
_HYPHENATED = re.compile(r"(\w)-\n(\w)")
_SPACES = re.compile(r"[ \t ]+")
_BLANK_LINES = re.compile(r"\n{3,}")


class ExtractionError(ValueError):
    """The file cannot give any usable text; the synchronisation fails with this message."""


@dataclass(frozen=True)
class PageText:
    number: int  # 1-based, as printed by PDF readers
    text: str


def normalize(text: str) -> str:
    """NFKC (Arabic presentation forms and ligatures become plain letters), clean whitespace."""
    text = unicodedata.normalize("NFKC", text).replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL.sub("", text)
    text = _HYPHENATED.sub(r"\1\2", text)
    lines = (_SPACES.sub(" ", line).strip() for line in text.split("\n"))
    return _BLANK_LINES.sub("\n\n", "\n".join(lines)).strip()


def extract_pages(path: Path, max_pages: int) -> list[PageText]:
    """Pages holding text, in order. Unreadable pages are skipped and logged, not fatal."""
    try:
        reader = PdfReader(path)
        locked = reader.is_encrypted and not reader.decrypt("")
        count = 0 if locked else len(reader.pages)
    except FileNotFoundError as exc:
        raise ExtractionError("Le fichier du document est introuvable sur le serveur") from exc
    except (PyPdfError, OSError, ValueError, KeyError, TypeError) as exc:
        raise ExtractionError("Le PDF est illisible ou endommagé") from exc
    if locked:
        raise ExtractionError("Le PDF est protégé par un mot de passe")
    if count == 0:
        raise ExtractionError("Le PDF ne contient aucune page")
    if count > max_pages:
        raise ExtractionError(f"Le PDF dépasse la limite de {max_pages} pages ({count} pages)")

    pages: list[PageText] = []
    failed: list[int] = []
    for number, page in enumerate(reader.pages, start=1):
        try:
            text = normalize(page.extract_text() or "")
        except Exception:  # pypdf raises many types on damaged content streams
            logger.warning("Page %s of %s could not be read", number, path.name, exc_info=True)
            failed.append(number)
            continue
        if text:
            pages.append(PageText(number, text))
    if not pages:
        if failed:
            raise ExtractionError("Aucune page du PDF n'a pu être lue (fichier endommagé)")
        raise ExtractionError(
            "Le PDF ne contient pas de texte (document numérisé ?) : l'OCR n'est pas pris en charge"
        )
    return pages
