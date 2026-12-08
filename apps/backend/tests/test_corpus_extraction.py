"""Web page extraction must not lose the labels and conditions that give a figure its meaning."""

from scripts.rag_eval.build_corpus import Text, boilerplate, clean, without_template


def extract(markup: str) -> list[str]:
    parser = Text()
    parser.feed(markup)
    return [t for _, t in parser.items]


def test_a_headline_written_in_a_header_tag_is_kept_and_the_site_header_is_not() -> None:
    markup = (
        "<header class='site'><p>Menu principal</p></header>"
        "<header class='bt_bb_headline'><h4>Les frais indiqués sont indicatifs.</h4></header>"
        "<p>Suite du texte.</p>"
    )

    assert extract(markup) == ["Les frais indiqués sont indicatifs.", "Suite du texte."]


def test_repeated_labels_that_qualify_a_fact_are_not_boilerplate() -> None:
    page = ["Frais national", "Frais international", "Prérequis : Licence", "Suivez-nous"]

    dropped = boilerplate([page] * 8)

    assert dropped == {"Suivez-nous"}
    kept = clean([("p", t) for t in page], dropped)
    assert "Frais international" in kept[0][1] and "Suivez-nous" not in kept[0][1]


def test_contact_lines_are_dropped_from_pages_but_not_from_the_contact_page() -> None:
    lines = ["info@iit.tn", "(+216) 70 28 26 00"]

    assert boilerplate([lines] * 8) == set(lines)
    assert boilerplate([lines] * 8, contact_page=True) == set()


def test_figures_written_alone_are_kept_and_bare_counters_are_not() -> None:
    kept = ["(+216) 70 28 26 00", "74 248 222", "+216 92.932.240", "800 €", "5 %", "01/09/2025"]
    dropped = ["1200", "00 000 000", "+216 12 345 678", "2 / 3", "johnsmith@example.com"]

    items = clean([("p", t) for t in ["Contact et tarifs", *kept, *dropped]], set())
    text = " ".join(t for _, t in items)

    assert all(value in text for value in kept)
    assert not any(value in text for value in dropped)


def test_a_contact_page_keeps_phones_and_addresses_repeated_in_every_footer() -> None:
    lines = ["74 248 222", "-Route Mharza km 1,5 Sfax", "Suivez-nous"]

    assert boilerplate([lines] * 8, contact_page=True) == {"Suivez-nous"}


def test_a_theme_demo_testimonial_and_template_address_are_removed() -> None:
    items = [
        ("p", "Responsable formation"),
        ("p", "info@avantage.co.uk"),
        ("h", "Miller Automation"),
        ("p", "Completely synergize resource taxing relationships via premier niche markets."),
        ("p", "PRISCILLA JACKSON"),
        ("h", "Débouchés"),
        ("p", "Successfully completing the programme opens the engineering cycle."),
        ("p", "Contact contact.test@iit.ens.tn"),
    ]

    assert without_template(items) == items[5:]
