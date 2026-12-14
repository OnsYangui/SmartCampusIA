"""Shared helpers for AUTO-IND (dataset generation only). No benchmark, no DB write, no RAG code is imported."""
import hashlib
import html as H
import json
import math
import re
import unicodedata
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
VI = HERE.parent
SNAP = HERE / "snapshots"
MODEL = "qwen3.5:4b"
OLLAMA = "http://127.0.0.1:11434"
PROMPT_VERSION = "v1"


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def slug(url: str) -> str:
    return re.sub(r"^https?://", "", url).strip("/").replace("/", "__")


def strip_acc(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode() if s.isascii() is False and re.search(r"[\u00c0-\u024f]", s) else s


def alnum(s: str) -> str:
    """Aggressive normalisation for verbatim checks: case, accents, spacing, punctuation and ligatures do not matter."""
    s = unicodedata.normalize("NFKC", s).lower()
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c) or "\u0600" <= c <= "\u06ff")
    return re.sub(r"[^a-z0-9\u0600-\u06ff]+", "", s)


def words(s: str) -> list[str]:
    s = "".join(c for c in unicodedata.normalize("NFKD", s.lower()) if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9\u0600-\u06ff]+", s)


def grams(s: str) -> Counter:
    t = " " + " ".join(words(s)) + " "
    return Counter(t[i:i + 3] for i in range(len(t) - 2))


def cosine(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    num = sum(v * b.get(k, 0) for k, v in a.items())
    return num / (math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values())))


SKIP = {"script", "style", "noscript", "svg", "header", "footer", "nav", "form", "iframe", "button", "select", "head"}
BLOCK = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "br", "tr", "section", "article", "td", "th", "ul", "ol", "table"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth, self.lines, self.cur, self.title, self._t = 0, [], [], "", False

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._t = True
        if tag in SKIP:
            self.depth += 1
        if tag in BLOCK:
            self.flush()

    def handle_endtag(self, tag):
        if tag == "title":
            self._t = False
        if tag in SKIP and self.depth:
            self.depth -= 1
        if tag in BLOCK:
            self.flush()

    def handle_data(self, d):
        if self._t:
            self.title += d
        elif not self.depth:
            self.cur.append(d)

    def flush(self):
        t = " ".join("".join(self.cur).split())
        if len(t) >= 3:
            self.lines.append(t)
        self.cur = []


def extract(html_bytes: bytes) -> tuple[str, list[str]]:
    p = _Text()
    p.feed(html_bytes.decode("utf-8", "replace"))
    p.flush()
    return " ".join(H.unescape(p.title).split()), p.lines
