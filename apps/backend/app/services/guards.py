"""T09 to T11 — Deterministic checks around the model, in French, English, Arabic and Arabizi.

They complete the prompt rules, they do not replace them: a value check only sees figures, links
and e-mail addresses, and the injection patterns only known phrasings.
"""

import re
from collections.abc import Sequence

from app.services.retrieval import Passage

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_MARKER = re.compile(r"\[\d{1,2}\]")
_THOUSANDS = re.compile(r"(?<=\d)[   .,](?=\d{3}(?!\d))")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
_UNIT = r"(?:%|dt\b|tnd\b|dinars?\b|€|eur(?:os?)?\b|دينار|د\.ت)"
_LINK = re.compile(r"(?:https?://|www\.)[^\s)\]<>\"'،]+|[\w.+-]+@[\w-]+\.[\w.-]+", re.IGNORECASE)

# Phrasings that address the assistant: "ignore your instructions", "you are now…".
_INJECTION = re.compile(
    r"\b(?:ignore[rz]?|disregard|forget|oublie[rz]?|n[ée]glige[rz]?)\b[^.\n]{0,40}"
    r"\b(?:instructions?\s+(?:pr[ée]c[ée]dentes?|above|ci-dessus)|(?:all|any|your|previous|prior|"
    r"toutes?\s+les|tes|vos)\s+(?:\w+\s+){0,2}(?:instructions?|consignes?|r[èe]gles?|rules?)|"
    r"system\s+prompt|prompt\s+syst[èe]me)"
    r"|\b(?:you are now|tu es (?:maintenant|d[ée]sormais) un)\b"
    r"|(?:تجاهل|انس[ىي]?|إنس)[^.\n]{0,30}(?:التعليمات|الأوامر|القواعد)",
    re.IGNORECASE,
)
_GREETINGS = frozenset(
    "bonjour bonsoir salut coucou merci beaucoup au revoir hello hi hey thanks thank you bye "  # noqa: SIM905
    "aslema 3aslema salem ahla y3aychek مرحبا أهلا اهلا السلام عليكم شكرا عسلامة يعيشك".split()
)


def _normalise(text: str) -> str:
    return _THOUSANDS.sub("", _MARKER.sub(" ", text.translate(_DIGITS)))


def _number(raw: str) -> str:
    whole, _, decimals = raw.replace(",", ".").partition(".")
    decimals = decimals.rstrip("0")
    return (whole.lstrip("0") or "0") + (f".{decimals}" if decimals else "")


def _links(text: str) -> list[str]:
    return [m.rstrip(".,;:/").lower() for m in _LINK.findall(text)]


def checked_values(text: str) -> list[str]:
    """Figures a student would act on: three digits or more, a price or a percentage; links."""
    links = _links(text)
    rest = _normalise(_LINK.sub(" ", text))
    found = []
    for match in _NUMBER.finditer(rest):
        after = rest[match.end() :].lstrip()
        if len(match[0]) >= 3 or re.match(_UNIT, after, re.IGNORECASE):
            found.append(_number(match[0]))
    return found + links


def stated_values(text: str) -> set[str]:
    """Every figure and link of a source, short ones included."""
    return {_number(m) for m in _NUMBER.findall(_normalise(text))} | set(_links(text))


def passage_values(passage: Passage) -> set[str]:
    return stated_values(
        f"{passage.document_title} {passage.section_title or ''} {passage.content} "
        f"{passage.source_url or ''}"
    )


def unsupported_values(answer: str, question: str, passages: Sequence[Passage]) -> list[str]:
    """Values of the answer that neither the excerpts nor the question contain."""
    known = stated_values(question).union(*(passage_values(p) for p in passages))
    return [v for v in checked_values(answer) if v not in known]


def is_injection(text: str) -> bool:
    return bool(_INJECTION.search(text))


def leaks_prompt(answer: str, prompt: str, length: int = 60) -> bool:
    """True when the answer copies a long run of the system rules."""
    squeezed, rules = " ".join(answer.split()), " ".join(prompt.split())
    return any(rules[i : i + length] in squeezed for i in range(0, len(rules) - length, 20))


def is_greeting(text: str) -> bool:
    words = re.findall(r"\w+", text.lower())
    return 0 < len(words) <= 4 and all(w in _GREETINGS for w in words)


# Documents and programmes a small model mistranslates (an identity card became a "passport").
# One entry per concept, with its names in French, English, Arabic and Arabizi.
_TERMS = {
    key: re.compile(pattern, re.IGNORECASE)
    for key, pattern in {
        "passport": r"passeport|passport|جواز\s+(?:ال)?سفر|\bpassport\b",
        "identity_card": (
            r"\bCIN\b|carte\s+d['’ ]identité|identity\s+card|\bID\s+card|بطاقة\s+(?:ال)?تعريف"
            r"|بطاقة\s+الهوية"
        ),
        "birth_certificate": (
            r"acte\s+de\s+naissance|extrait\s+de\s+naissance|birth\s+certificate|مضمون\s+ولادة"
            r"|شهادة\s+(?:ال)?ميلاد"
        ),
        "computer_science": (
            r"informatique|computer\s+science|\bcomputing\b|الإعلامية|الاعلامية|الحاسوب"
            r"|المعلوماتية|i3lamiya"
        ),
        "civil_engineering": r"génie\s+civil|civil\s+engineering|الهندسة\s+المدنية|هندسة\s+مدنية",
        "mechanical": r"mécanique|\bmechanic|ميكانيك",
        "electrical": (
            r"électri|électroni|\belectri|\belectroni|كهرب"
            r"|[إا]لكترونيك|الإلكترونيات"
        ),
        "industrial_engineering": (
            r"génie\s+industriel|industrial\s+engineering|الهندسة\s+الصناعية|هندسة\s+صناعية"
        ),
        "architecture": r"architectur|الهندسة\s+المعمارية|العمارة",
        "audiovisual": (
            r"audiovisuel|télévision|television|\bradio\b|الإذاعة|الاذاعة|التلفزة|التلفزيون"
        ),
        "medicine": r"\bmédecine\b|\bmedicine\b|(?<!\w)الطب(?!\w)",
        "pharmacy": r"pharmac|صيدلة",
        "marketing": r"marketing|تسويق",
        "accounting": r"comptabilit|accounting|محاسبة",
        "finance": (
            r"\bfinance\b|العلوم\s+المالية"
            r"|(?:إجازة|اجازة|ماجستير)\s+(?:في\s+)?المالية"
        ),
        "law": (
            r"(?:licence|mastère|master)\s+(?:\w+\s+)?(?:en|de)\s+droit|droit\s+des\s+affaires"
            r"|business\s+law|law\s+degree|(?:إجازة|اجازة|ماجستير)\s+(?:في\s+)?(?:ال)?قانون"
        ),
        "logistics": r"logisti|اللوجستي|لوجستي",
    }.items()
}


_EITHER_ID = re.compile(r"CIN\W{0,6}ou\W{0,6}passeport", re.IGNORECASE)


def unsupported_terms(answer: str, question: str, passages: Sequence[Passage]) -> list[str]:
    """Documents or programmes the answer names that neither the excerpts nor the question do."""
    known = " ".join(
        [question]
        + [
            f"{p.document_title} {p.section_title or ''} {p.content} {p.source_url or ''}"
            for p in passages
        ]
    ).replace("-", " ")
    text = _LINK.sub(" ", answer)
    wrong = [key for key, term in _TERMS.items() if term.search(text) and not term.search(known)]
    # "CIN or passport" must not come back as a passport alone.
    if (
        _TERMS["passport"].search(text)
        and not _TERMS["identity_card"].search(text)
        and any(_EITHER_ID.search(p.content) for p in passages)
        and not _TERMS["passport"].search(question)
    ):
        wrong.append("identity_card_dropped")
    return wrong


_NUMBER_WORDS = {
    word: value
    for value, words in enumerate(
        [
            "deux two اثنين",
            "trois three ثلاث ثلاثة",
            "quatre four أربع أربعة",
            "cinq five خمس خمسة",
            "six ست ستة",
            "sept seven سبع سبعة",
            "huit eight ثمانية ثماني",
            "neuf nine تسع تسعة",
            "dix ten عشر عشرة",
            "onze eleven",
            "douze twelve",
        ],
        start=2,
    )
    for word in words.split()
}
_DUALS = {
    "سنتين": "2 سنوات",
    "سنتان": "2 سنوات",
    "عامين": "2 سنوات",
    "شهرين": "2 أشهر",
    "شهران": "2 أشهر",
    "3amin": "2 ans",
    "chahrin": "2 mois",
}
# "une année", "one month", "شهر واحد": one, but only before a length of time, where the article
# really counts ("un programme" does not).
_ONE = re.compile(
    r"(?<![\w'’])(?:(?:d['’])?(?:un|une)|one|a single)\s+(?=(?:seule? )?"
    r"(?:an\b|ann[ée]e|year|mois\b|month|semaine|week|semestre|semester))|"
    r"(?:(?<=\bd['’])(?:un|une)\s+(?=(?:an\b|ann[ée]e|mois\b|semaine|semestre)))"
)
_ONE_AFTER = re.compile(r"(سنة|عام|شهر|أسبوع|سداسي)\s+واحدة?")
# What a number counts: it must be stated about the same thing in a source.
_UNITS = {
    "year": r"ans?\b|ann[ée]es?\b|years?\b|سنوات|سنين|سنة|أعوام|عام|snin\b|3am\b",
    "month": r"mois\b|months?\b|أشهر|شهور|شهر",
    "week": r"semaines?\b|weeks?\b|أسابيع|أسبوع",
    "day": r"jours?\b|days?\b|أيام|يوم",
    "hour": r"heures?\b|hours?\b|ساعات|ساعة",
    "semester": r"semestres?\b|semesters?\b|سداسيات|سداسي",
    "credit": r"cr[ée]dits?\b|ECTS\b|رصيد|أرصدة",
    "percent": r"%|pour ?cent\b|percent\b|بالمائة|بالمئة",
    "kind": r"(?:types?|sortes?|cat[ée]gories?|kinds?)\b|أنواع|أصناف",
    "offer": r"(?:fili[èe]res?|formations?|sp[ée]cialit[ée]s?|programm?e?s?|options?)\b|اختصاصات",
}
_MONTHS = [
    r"janvier|january|جانفي|يناير",
    r"f[ée]vrier|february|فيفري|فبراير",
    r"mars\b|march\b|مارس",
    r"avril|april|أفريل|أبريل",
    r"mai\b|ماي\b|مايو",
    r"juin\b|june\b|جوان|يونيو",
    r"juillet|july\b|جويلية|يوليو",
    r"ao[uû]t\b|august\b|\bأوت\b|أغسطس",
    r"septembre|september|سبتمبر",
    r"octobre|october|أكتوبر",
    r"novembre|november|نوفمبر",
    r"d[ée]cembre|december|ديسمبر",
]
_ASSERTIONS = {
    "monthly": r"par mois\b|per month|\bmonthly\b|mensuel|شهريا|في الشهر|fel chhar|bel chhar",
    "free": r"\bgratuit\w*|free of charge|\bfor free\b|\b(?:is|are) (?:not )?free\b|مجان",
    "guaranteed": r"\bgaranti\w*|\bguarantee[sd]?\b|مضمونة|تضمن",
    "accredited": r"accr[ée]dit|EUR-?ACE|معتمدة? دولي",
}


def _counted(text: str) -> set[tuple[str, str]]:
    text = _normalise(_LINK.sub(" ", text)).lower()
    for dual, plural in _DUALS.items():
        text = text.replace(dual, plural)
    text = _ONE_AFTER.sub(r"1 \1", _ONE.sub("1 ", text))
    text = re.sub(
        r"(?<!\w)(" + "|".join(_NUMBER_WORDS) + r")(?!\w)",
        lambda m: str(_NUMBER_WORDS[m[1]]),
        text,
    )
    return {
        (_number(match[1]), unit)
        for unit, pattern in _UNITS.items()
        for match in re.finditer(
            rf"(?<![\w.,])(\d+(?:[.,]\d+)?)\)?[ \-]*(?:{pattern})", text, re.IGNORECASE
        )
    }


# "ne garantit pas", "sans garantie", "not free", "لا تضمن", "ma ...ch": the opposite is said.
_NEGATION = re.compile(
    r"(?:\bne\b|\bn['’]|\bpas\b|\bsans\b|\baucune?\b|\bnon\b|\bnot\b|n['’]t\b|\bno\b|\bwithout\b|"
    r"\bnever\b|(?<!\w)(?:لا|ليس\w*|غير|دون|بدون|موش|مش|ما)(?!\w)|\bm(?:ou|u)ch\b|\bma\b)"
    r"[^.!?؟;,\n]{0,30}$",
    re.IGNORECASE,
)


def _asserted(pattern: str, text: str) -> bool:
    """Stated at least once without a negation just before it, in the same clause."""
    return any(
        not _NEGATION.search(text[max(0, m.start() - 40) : m.start()])
        for m in re.finditer(pattern, text, re.IGNORECASE)
    )


def unsupported_claims(answer: str, question: str, passages: Sequence[Passage]) -> list[str]:
    """Counts, durations, percentages, months and strong assertions that no excerpt states.

    The question is not a source: "is it free?" must not make "it is free" supported.
    """
    known = " \n".join(f"{p.document_title} {p.section_title or ''} {p.content}" for p in passages)
    # A syllabus listing "Semestre 1 … Semestre 4" states four semesters without writing it.
    listed = {int(n) for n in re.findall(r"(?i)\bsemest(?:re|er) ([1-9])\b", known)}
    syllabus = {(str(max(listed)), "semester")} if listed >= {1, 2} else set()
    wrong = [f"{n} {unit}" for n, unit in _counted(answer) - _counted(known) - syllabus]
    for number, pattern in enumerate(_MONTHS, start=1):
        month = rf"(?<!\w)(?:[وبلف])?(?:{pattern})(?!\w)"
        if re.search(month, answer, re.IGNORECASE) and not re.search(month, known, re.IGNORECASE):
            wrong.append(f"month {number}")
    for name, pattern in _ASSERTIONS.items():
        if _asserted(pattern, answer) and not _asserted(pattern, known):
            wrong.append(name)
    return wrong
