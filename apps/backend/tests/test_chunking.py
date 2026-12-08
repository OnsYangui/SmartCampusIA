"""SA-45 — Structure-aware chunking: limits, overlap, sections, pages and determinism."""

from app.services.chunking import chunk_pages
from app.services.text_extraction import PageText

SENTENCE = "Le dossier de candidature comprend le relevé de notes du baccalauréat. "


def test_paragraphs_are_packed_up_to_the_limit_with_an_overlap() -> None:
    page = PageText(1, SENTENCE * 40)

    chunks = chunk_pages([page], max_chars=300, overlap=60)

    assert len(chunks) > 5
    assert all(len(chunk.content) <= 300 for chunk in chunks)
    for previous, following in zip(chunks, chunks[1:], strict=False):
        assert following.content[:30] in previous.content  # the overlap repeats the end


def test_headings_open_sections_that_follow_the_text_across_pages() -> None:
    pages = [
        PageText(1, "1. Conditions d'admission\nBaccalauréat scientifique exigé."),
        PageText(2, "Une moyenne est demandée.\nARTICLE 4 Frais\nLe barème est publié."),
    ]

    chunks = chunk_pages(pages, max_chars=500, overlap=50)

    assert [(c.page_number, c.section_title, c.content) for c in chunks] == [
        (1, "1. Conditions d'admission", "Baccalauréat scientifique exigé."),
        (2, "1. Conditions d'admission", "Une moyenne est demandée."),
        (2, "ARTICLE 4 Frais", "Le barème est publié."),
    ]
    assert [c.position for c in chunks] == [0, 1, 2]
    assert chunks[2].embedding_text() == "ARTICLE 4 Frais\nLe barème est publié."


def test_numbers_inside_sentences_are_not_headings_and_noise_is_dropped() -> None:
    page = PageText(1, "12.5 de moyenne au minimum\n20 places sont ouvertes\n— 3 —\n\n7")

    chunks = chunk_pages([page], max_chars=500, overlap=50)

    assert len(chunks) == 1
    assert chunks[0].section_title is None
    assert chunks[0].content == "12.5 de moyenne au minimum 20 places sont ouvertes"


def test_arabic_numbered_headings_are_recognised() -> None:
    page = PageText(1, "2. شروط القبول\nيجب تقديم شهادة الباكالوريا.")

    [chunk] = chunk_pages([page], max_chars=500, overlap=50)

    assert chunk.section_title == "2. شروط القبول"
    assert chunk.content == "يجب تقديم شهادة الباكالوريا."


def test_an_endless_token_is_cut_without_losing_text() -> None:
    token = "x" * 1000
    chunks = chunk_pages([PageText(1, token)], max_chars=300, overlap=0)

    assert all(len(c.content) <= 300 for c in chunks)
    assert "".join(c.content for c in chunks) == token


def test_the_same_text_always_gives_the_same_fragments() -> None:
    pages = [PageText(1, SENTENCE * 30), PageText(2, "IV. Frais\n" + SENTENCE * 10)]

    assert chunk_pages(pages, 400, 80) == chunk_pages(pages, 400, 80)


def test_no_page_no_fragment() -> None:
    assert chunk_pages([], 400, 80) == []


def test_right_to_left_headings_extracted_in_visual_order_are_put_back() -> None:
    # What pypdf returns for an Arabic PDF printed by a browser (headings "1." and "4.").
    page = PageText(
        1,
        ". المرحلة التحضيرية المندمجة1\n.باكالوريا علمية\n"
        "ISB . الإجازة في التصرف بالمعهد4\n.مفتوحة لحاملي شهادة الباكالوريا",
    )

    chunks = chunk_pages([page], max_chars=500, overlap=50)

    assert [(c.section_title, c.content) for c in chunks] == [
        ("1. المرحلة التحضيرية المندمجة", ".باكالوريا علمية"),
        ("4. الإجازة في التصرف بالمعهد ISB", ".مفتوحة لحاملي شهادة الباكالوريا"),
    ]


def test_a_latin_code_inside_arabic_text_is_not_a_heading() -> None:
    page = PageText(1, ": شهادة المرحلة التحضيرية أوDC-SC-17 معايير القبول\nتكنولوجيا")

    [chunk] = chunk_pages([page], max_chars=500, overlap=50)

    assert chunk.section_title is None


def test_a_value_written_as_a_heading_with_nothing_under_it_is_kept() -> None:
    page = PageText(1, "1. 74 248 222\n2. 70 282 610\n3. Adresse\nRoute de Tunis\n4. Taux : 100%")

    text = " ".join(f"{c.section_title} {c.content}" for c in chunk_pages([page], 1200, 150))

    assert all(v in text for v in ("74 248 222", "70 282 610", "Route de Tunis", "Taux : 100%"))
