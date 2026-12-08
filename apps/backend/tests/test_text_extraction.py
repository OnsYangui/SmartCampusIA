"""SA-44 — Text extraction from the official PDFs, with page numbers and safe failures."""

from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter

from app.services.text_extraction import ExtractionError, extract_pages, normalize
from tests.indexing_support import make_pdf


def write(tmp_path: Path, content: bytes, name: str = "doc.pdf") -> Path:
    path = tmp_path / name
    path.write_bytes(content)
    return path


def test_every_page_keeps_its_number_and_blank_pages_are_skipped(tmp_path: Path) -> None:
    pdf = make_pdf([["Présentation de l'IIT"], [""], ["Frais d'inscription", "Voir le barème."]])

    pages = extract_pages(write(tmp_path, pdf), max_pages=10)

    assert [page.number for page in pages] == [1, 3]
    assert pages[0].text == "Présentation de l'IIT"
    assert pages[1].text == "Frais d'inscription\nVoir le barème."


def test_a_pdf_without_text_is_refused_with_the_ocr_reason(tmp_path: Path) -> None:
    with pytest.raises(ExtractionError, match="OCR"):
        extract_pages(write(tmp_path, make_pdf([[""], [""]])), max_pages=10)


@pytest.mark.parametrize(
    "content",
    [b"", b"%PDF-1.4\n", b"%PDF-1.4\n1 0 obj << /Type /Catalog >> garbage", b"not a pdf at all"],
)
def test_empty_truncated_and_corrupted_files_fail_cleanly(tmp_path: Path, content: bytes) -> None:
    with pytest.raises(ExtractionError):
        extract_pages(write(tmp_path, content), max_pages=10)


def test_a_missing_file_fails_cleanly(tmp_path: Path) -> None:
    with pytest.raises(ExtractionError, match="introuvable"):
        extract_pages(tmp_path / "absent.pdf", max_pages=10)


def test_too_many_pages_are_refused(tmp_path: Path) -> None:
    pdf = make_pdf([["page"]] * 3)
    with pytest.raises(ExtractionError, match="limite de 2 pages"):
        extract_pages(write(tmp_path, pdf), max_pages=2)


def test_a_password_protected_pdf_is_refused(tmp_path: Path) -> None:
    writer = PdfWriter(clone_from=PdfReader(write(tmp_path, make_pdf([["secret"]]), "clear.pdf")))
    writer.encrypt(user_password="motdepasse", algorithm="RC4-128")
    locked = tmp_path / "locked.pdf"
    with locked.open("wb") as target:
        writer.write(target)

    with pytest.raises(ExtractionError, match="mot de passe|illisible"):
        extract_pages(locked, max_pages=10)


def test_normalize_cleans_what_breaks_search_and_prompts() -> None:
    # Arabic presentation forms → base letters, ligature, hyphenation, control and bidi marks.
    raw = "ﺍﻟﺘﺴﺠﻴﻞ ﬁlière infor-\nmatique\x00‮  fin\r\n\n\n\nsuite"

    assert normalize(raw) == "التسجيل filière informatique fin\n\nsuite"


@pytest.mark.parametrize(
    ("wrapped", "expected"),
    [
        ("dept.genie-\ncivil@iit.ens.tn", "dept.genie-civil@iit.ens.tn"),
        ("https://isb.tn/droit-\nprive/", "https://isb.tn/droit-prive/"),
        ("Technico-\nCommercial", "Technico-Commercial"),
        ("socio-\néconomique", "socio-économique"),
        ("2025-\n2026", "2025-2026"),
        ("infor-\nmatique", "informatique"),
    ],
)
def test_a_line_break_does_not_remove_a_meaningful_hyphen(wrapped: str, expected: str) -> None:
    assert normalize(wrapped) == expected


def test_a_browser_pdf_keeps_every_hyphen_it_wraps_on() -> None:
    # Chrome never hyphenates words itself: its line-end hyphens belong to the text.
    assert normalize("après-\nvente", soft_hyphens=False) == "après-vente"
