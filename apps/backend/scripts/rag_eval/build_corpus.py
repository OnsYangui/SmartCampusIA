# ruff: noqa: E501
"""Official pages -> clean HTML -> PDF (headless Chrome), one numbered section per heading.

Stdlib only. Keeps the page's own text (headings and paragraphs of the main content); drops menus,
forms, scripts and footers. Each PDF starts with its source URL, collection date and SHA-256.
Synthetic distractors are written separately, with a visible "FICTIF" banner.

    python -m scripts.rag_eval.build_corpus bench/results/corpus
"""

import hashlib
import html
import json
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
SKIP = {
    "script",
    "style",
    "noscript",
    "nav",
    "header",
    "footer",
    "form",
    "aside",
    "svg",
    "iframe",
    "button",
    "select",
    "option",
}
BLOCK = {
    "p",
    "li",
    "div",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "td",
    "th",
    "br",
    "tr",
    "section",
    "article",
}
HEAD = {"h1", "h2", "h3", "h4"}
# Repeated across pages, yet they say what a figure means or when it applies: never boilerplate.
FACT = re.compile(
    r"(?i)frais|pr[ée]-?requis|^contact$|date limite|^semestre|dur[ée]e|\d\s?(?:DT\b|€)"
    r"|indicatif|majoration|droit d.inscription"
)
# Eight digits, with an optional Tunisian prefix and the usual separators.
PHONE = re.compile(
    r"(?<![\d+])(?:(?:\(?\+\s?216\)?|00216)[ .\-]?)?[2-9]\d(?:[ .\-]?\d){6}(?![ .\-]?\d)"
)
FIGURE = re.compile(r"\d\s?[%€$]|[€$]\s?\d|\d{1,2}[/.]\d{1,2}[/.]\d{4}|20\d\d\s?[/\-]\s?20\d\d")
# Addresses of the reserved example domains and of the demo content shipped with a site theme.
PLACEHOLDER = re.compile(r"(?i)[\w.+-]+@(?:example\.\w+|avantage\.(?:co\.uk|com|ca|jp|fr|de))")
# "Corporate lorem ipsum" of theme demos: adverb-led English sentences made of buzzwords.
_FILLER_OPENING = re.compile(r"^[A-Z][a-z]+ly\s+[a-z]+\b")
_BUZZWORDS = re.compile(
    r"(?i)resource[- ](?:leveling|taxing)|synergi[sz]e|e-tailers|niche markets|core competencies|"
    r"B2B users|potentialities|plagiari[sz]e|high-yield alignments|parallel platforms|"
    r"extensible testing|customer service|manufactured products|supply chains|e-commerce|"
    r"intellectual capital|installed base|worldwide methodologies|web-enabled|outside the box|"
    r"process-centric|turnkey channels|cross-media|multimedia based"
)
_PERSON = re.compile(r"[A-ZÀ-Þ]{2,}(?:[ -][A-ZÀ-Þ]{2,}){1,2}")
_CONTACT_LABEL = re.compile(r"(?i)responsable(?: de(?: la)?)? formation|contact|e-?mail")


def is_filler(text: str) -> bool:
    return bool(_FILLER_OPENING.match(text)) and bool(_BUZZWORDS.search(text))


def without_template(items: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Drops a theme's demo content: filler testimonials with their company and person, and
    template addresses with the label that only introduced them. Nothing is put in their place."""
    drop: set[int] = set()
    for i, (_, text) in enumerate(items):
        if is_filler(text):
            drop.add(i)
            # A testimonial: company heading, filler, person in capitals.
            if i + 1 < len(items) and _PERSON.fullmatch(items[i + 1][1]):
                drop.add(i + 1)
                if i and items[i - 1][0] == "h":
                    drop.add(i - 1)
        elif PLACEHOLDER.search(text) and not PLACEHOLDER.sub("", text).strip():
            drop.add(i)
            j = i - 1
            while j in drop:
                j -= 1
            if j >= 0 and _CONTACT_LABEL.fullmatch(items[j][1]):
                drop.add(j)
    return [item for i, item in enumerate(items) if i not in drop]


CONTACT = re.compile(
    r"(?i)@|\+\s?216|téléphone|adresse|\broute\b|\brue\b|avenue|technop|^(?:phone|address|email)$"
)


def boilerplate(pages: list, contact_page: bool = False) -> set[str]:
    """Paragraphs found on six pages or more, except those that carry facts."""
    count: dict[str, int] = {}
    for texts in pages:
        for text in set(texts):
            count[text] = count.get(text, 0) + 1
    return {
        t
        for t, n in count.items()
        if n >= 6
        and not FACT.search(t)
        and not (contact_page and (CONTACT.search(t) or PHONE.search(t)))
    }


class Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.headers: list[bool] = []  # True for a headline of the page builder
        self.items: list[tuple[str, str]] = []  # ("h"|"p", text)
        self.buf: list[str] = []
        self.kind = "p"
        self.title = ""
        self.in_title = False

    def flush(self) -> None:
        text = re.sub(r"\s+", " ", "".join(self.buf)).strip()
        if text:
            self.items.append((self.kind, text))
        self.buf, self.kind = [], "p"

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self.in_title = True
        # The page builder writes headings and footnotes in <header>: only the others are chrome.
        content = tag == "header" and "bt_bb_headline" in (dict(attrs).get("class") or "")
        if tag == "header":
            self.headers.append(content)
        if tag in SKIP and not content:
            self.skip += 1
        if tag in BLOCK and not self.skip:
            self.flush()
            if tag in HEAD:
                self.kind = "h"

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        content = tag == "header" and bool(self.headers) and self.headers.pop()
        if tag in SKIP and not content:
            self.skip = max(0, self.skip - 1)
        if tag in BLOCK and not self.skip:
            self.flush()

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif not self.skip:
            self.buf.append(data)


def informative(text: str) -> bool:
    """A line without a single letter says something only if it is a phone, price, rate or date."""
    if not re.fullmatch(r"[\W\d_]+", text):
        return True
    if FIGURE.search(text):
        return True
    digits = [re.sub(r"\D", "", m)[-8:] for m in PHONE.findall(text)]
    return any(len(set(d)) > 2 and d != "12345678" for d in digits)


def clean(items: list[tuple[str, str]], boiler: set[str]) -> list[tuple[str, str]]:
    """Real headings only; short lines are merged into the paragraph before them; site-wide
    boilerplate (a paragraph present on many pages) and exact repeats within a page are dropped."""
    seen, out = set(), []
    for kind, text in without_template(items):
        if text in boiler:
            continue
        text = PLACEHOLDER.sub("", text).strip()
        if len(text) < 3 or text in seen or not informative(text):
            continue
        seen.add(text)
        if kind == "p" and out and out[-1][0] == "p" and len(text) < 80 and len(out[-1][1]) < 900:
            out[-1] = ("p", out[-1][1] + " " + text)
        else:
            out.append((kind, text))
    return out


def page_html(meta: dict, title: str, items: list[tuple[str, str]], banner: str = "") -> str:
    body, n = [], 0
    for kind, text in items:
        if kind == "h":
            n += 1
            body.append(f"<h2>{n}. {html.escape(text)}</h2>")
        else:
            body.append(f"<p>{html.escape(text)}</p>")
    rtl = len(re.findall(r"[؀-ۿ]", " ".join(t for _, t in items))) > 0.4 * sum(
        len(t) for _, t in items
    )
    return (
        f"<html lang='{'ar' if rtl else 'fr'}' dir='{'rtl' if rtl else 'ltr'}'><meta charset='utf-8'>"
        "<style>body{font-family:Arial;font-size:11pt}h2{font-size:13pt}</style>"
        f"<body><h1>{html.escape(title.upper())}</h1><p>{banner}Source : {meta['final_url']} · relevé le "
        f"{meta['collected_on']} · SHA-256 {meta['sha256'][:16]}</p>{''.join(body)}</body></html>"
    )


def main(root: Path) -> None:
    manifest = json.loads((root / "manifest.json").read_text("utf-8"))
    parsed = {}
    for url, meta in manifest.items():
        raw = root / "raw" / f"{meta['slug']}.html"
        if meta["status"] == 200 and raw.exists():
            parser = Text()
            parser.feed(raw.read_text("utf-8", "replace"))
            parsed[url] = (meta, parser.title, parser.items)
    texts = [[t for _, t in items] for _, _, items in parsed.values()]
    boiler, of_contact = boilerplate(texts), boilerplate(texts, contact_page=True)
    (root / "pdf").mkdir(exist_ok=True)
    built = {}
    for url, (meta, raw_title, raw_items) in parsed.items():
        contact = "contact" in meta["slug"]
        items = clean(raw_items, of_contact if contact else boiler)
        words = sum(len(t.split()) for _, t in items)
        title = re.sub(r"\s+", " ", raw_title).split("|")[0].strip() or meta["slug"]
        if words < (5 if contact else 80):
            continue
        page = root / "pdf" / f"{meta['slug']}.html"
        page.write_text(page_html(meta, title, items), "utf-8")
        pdf = page.with_suffix(".pdf")
        pdf.unlink(missing_ok=True)
        subprocess.run(
            [
                CHROME,
                "--headless=new",
                "--disable-gpu",
                f"--user-data-dir={root.resolve() / 'chrome-profile'}",
                f"--print-to-pdf={pdf.resolve()}",
                "--no-pdf-header-footer",
                page.resolve().as_uri(),
            ],
            capture_output=True,
            timeout=120,
        )
        built[url] = {
            "pdf": pdf.name,
            "title": title,
            "words": words,
            "institution": meta["institution"],
            "kind": "official",
            "status": "archived" if meta["slug"].endswith("old") else "active",
            "source_url": meta["final_url"],
            "collected_on": meta["collected_on"],
            # The version covers the extraction too: a better reading of the same page is new.
            "sha256": hashlib.sha256(
                (meta["sha256"] + json.dumps(items, ensure_ascii=False)).encode()
            ).hexdigest(),
        }
    (root / "documents.json").write_text(json.dumps(built, ensure_ascii=False, indent=1), "utf-8")
    print(
        f"{len(built)} documents, {sum(d['words'] for d in built.values())} words, {len(boiler)} boilerplate paragraphs dropped"
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
