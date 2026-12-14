# ruff: noqa: E501  (sentences in four languages read better unbroken)
"""Synthetic grounded scenarios on invented schools. Nothing here is real or about IIT/ISB.

French, English and Standard Arabic answers are written from templates. Derja answers are DRAFTS
by a non-native (Claude): they count for nothing until a Tunisian corrects and approves them.
Arabizi is left empty on purpose: only Tunisians write it.
"""

import json
import random
from types import SimpleNamespace

from app.services.chat import SYSTEM_PROMPT, _question_turn
from app.services.retrieval import render_context

SCHOOLS = {
    "IQM": "Institut Qamar-Mizan",
    "ESO": "École Sahel-Orbite",
    "FDN": "Faculté Dar-Nawra",
    "IPY": "Institut Yasmina-Vert",
}
PROGRAMMES = (
    "Génie Civil", "Génie Informatique", "Mécatronique", "Droit des Affaires", "Comptabilité",
    "Marketing Digital", "Architecture d'Intérieur", "Génie Biomédical", "Logistique",
    "Finance", "Design Graphique", "Génie Énergétique",
)  # fmt: skip
CONDITIONS = (
    {"fr": "baccalauréat et étude du dossier", "en": "the baccalaureate and a review of the application file", "ar": "الباكالوريا ودراسة الملف", "derja": "الباك ودراسة الملف"},
    {"fr": "baccalauréat scientifique et entretien", "en": "a science baccalaureate and an interview", "ar": "باكالوريا علمية ومقابلة", "derja": "باك علمي وأنترفيو"},
    {"fr": "licence dans la spécialité et test écrit", "en": "a bachelor's degree in the field and a written test", "ar": "إجازة في الاختصاص واختبار كتابي", "derja": "ليسانس في الاختصاص وتاست مكتوب"},
    {"fr": "deux années préparatoires réussies", "en": "two successfully completed preparatory years", "ar": "سنتان تحضيريتان ناجحتان", "derja": "زوز سنين تحضيري ناجحين"},
)  # fmt: skip
DOCUMENTS = {
    "fr": ("copie de la carte d'identité", "relevé de notes", "copie du diplôme", "deux photos"),
    "en": ("a copy of the identity card", "the transcript of marks", "a copy of the diploma", "two photos"),
    "ar": ("نسخة من بطاقة التعريف", "كشف الأعداد", "نسخة من الشهادة", "صورتان"),
    "derja": ("كوبي من الكارت ديدنتيتي", "روليفي الأعداد", "كوبي من الديبلوم", "زوز تصاور"),
}  # fmt: skip
QUESTIONS = {
    "fees": {"fr": "Combien coûte {p} à {s} ?", "en": "How much is {p} at {s}?", "ar": "كم تبلغ معاليم {p} في {s}؟", "derja": "قداش المعلوم متاع {p} في {s}؟"},
    "admission": {"fr": "Quelles sont les conditions d'accès à {p} à {s} ?", "en": "What are the entry requirements for {p} at {s}?", "ar": "ما هي شروط القبول في {p} في {s}؟", "derja": "شنوة الشروط باش ندخل {p} في {s}؟"},
    "documents": {"fr": "Quels documents pour s'inscrire en {p} à {s} ?", "en": "Which documents do I need for {p} at {s}?", "ar": "ما هي وثائق التسجيل في {p} في {s}؟", "derja": "شنوة الأوراق باش نسجل في {p} في {s}؟"},
    "deadline": {"fr": "Quelle est la date limite pour {p} à {s} ?", "en": "What is the application deadline for {p} at {s}?", "ar": "ما هو آخر أجل للتسجيل في {p} في {s}؟", "derja": "وقتاش آخر أجل متاع {p} في {s}؟"},
    "followup": {"fr": "Et les frais ?", "en": "And the fees?", "ar": "وكم المعاليم؟", "derja": "وقداش المعلوم؟"},
    "missing": {"fr": "Y a-t-il un foyer pour les étudiants de {s} ?", "en": "Is there student housing at {s}?", "ar": "هل يوجد مبيت لطلبة {s}؟", "derja": "فما مبيت للطلبة متاع {s}؟"},
    "clarify": {"fr": "Quels sont les frais ?", "en": "What are the fees?", "ar": "كم المعاليم؟", "derja": "قداش المعلوم؟"},
}  # fmt: skip
OPENING = {  # first turn of a follow-up
    "fr": ("Je m'intéresse à {p} à {s}.", "Que souhaitez-vous savoir sur {p} à {s} ? [1]"),
    "en": ("I am interested in {p} at {s}.", "What would you like to know about {p} at {s}? [1]"),
    "ar": ("أنا مهتم بـ {p} في {s}.", "ماذا تريد أن تعرف عن {p} في {s}؟ [1]"),
    "derja": ("نحب نقرا {p} في {s}.", "شنوة تحب تعرف على {p} في {s}؟ [1]"),
}
ANSWERS = {
    "fees": {"fr": "{p} à {s} : {fee} DT pour 9 mois [1], plus {reg} DT de frais d'inscription [1]. Une majoration de {rise} % s'applique dès la deuxième année [1].", "en": "{p} at {s}: {fee} DT for 9 months [1], plus a {reg} DT registration fee [1]. A {rise} % increase applies from the second year [1].", "ar": "{p} في {s}: {fee} دينار لمدة 9 أشهر [1]، مع معلوم تسجيل قدره {reg} دينار [1]. وتطبق زيادة بنسبة {rise} % ابتداء من السنة الثانية [1].", "derja": "{p} في {s}: {fee} دينار على 9 شهور [1]، وزيد {reg} دينار تسجيل [1]. ومن العام الثاني فما زيادة {rise} % [1]."},
    "admission": {"fr": "Pour {p} à {s}, il faut : {cond} [1].", "en": "For {p} at {s} you need {cond} [1].", "ar": "للقبول في {p} في {s} يلزم: {cond} [1].", "derja": "باش تدخل {p} في {s} يلزمك: {cond} [1]."},
    "documents": {"fr": "Le dossier de {p} à {s} comprend : {docs} [1].", "en": "The {p} application at {s} includes {docs} [1].", "ar": "يتضمن ملف {p} في {s}: {docs} [1].", "derja": "الدوسي متاع {p} في {s} فيه: {docs} [1]."},
    "deadline": {"fr": "La date limite pour {p} à {s} est le {date} [1].", "en": "The deadline for {p} at {s} is {date} [1].", "ar": "آخر أجل للتسجيل في {p} في {s} هو {date} [1].", "derja": "آخر أجل متاع {p} في {s} هو {date} [1]."},
    "missing": {"fr": "Les extraits ne disent rien sur un foyer. Contactez {s}.", "en": "The excerpts say nothing about student housing. Please contact {s}.", "ar": "لا تذكر المقتطفات شيئا عن المبيت. اتصل بـ {s}.", "derja": "ما لقيتش حتى معلومة على المبيت. اتصل بـ {s}."},
    "clarify": {"fr": "Pour quel établissement : {s} ou {other} ?", "en": "For which school: {s} or {other}?", "ar": "لأي مؤسسة: {s} أم {other}؟", "derja": "على أنا مؤسسة تحكي: {s} ولا {other}؟"},
}  # fmt: skip
ANSWERS["followup"] = ANSWERS["fees"]
# Refusals and clarifications are a third of the cases.
KINDS = (
    "fees",
    "admission",
    "documents",
    "deadline",
    "followup",
    "missing",
    "clarify",
    "fees",
    "missing",
)


def scenario(number: int) -> dict:
    """One invented case; the same number always gives the same case."""
    draw = random.Random(number)
    school, other = draw.sample(list(SCHOOLS), 2)
    return {
        "id": f"sc{number:04d}",
        "kind": KINDS[number % len(KINDS)],
        "school": school,
        "other": other,
        "programme": draw.choice(PROGRAMMES),
        "fee": draw.randrange(3000, 9000, 50),
        "reg": draw.randrange(250, 950, 10),
        "rise": draw.randrange(2, 9),
        "date": f"{draw.randrange(1, 29):02d}/{draw.randrange(7, 11):02d}/{draw.choice((2027, 2028))}",
        "condition": draw.randrange(len(CONDITIONS)),
        "documents": sorted(draw.sample(range(4), 3)),
    }


def passages(case: dict) -> list:
    name, programme = SCHOOLS[case["school"]], case["programme"]

    def page(title: str, text: str) -> SimpleNamespace:
        return SimpleNamespace(document_title=title, document_version=1, page_number=None, section_title=programme, content=text)  # fmt: skip

    first = page(
        f"{programme} - {case['school']}",
        f"{name} ({case['school']}). Formation {programme}.\n"
        f"Frais : {case['fee']} DT / 9 mois. Droit d'inscription : {case['reg']} DT. "
        f"Majoration de {case['rise']} % à partir de la deuxième année.\n"
        f"Conditions d'accès : {CONDITIONS[case['condition']]['fr']}.\n"
        f"Dossier : {', '.join(DOCUMENTS['fr'][i] for i in case['documents'])}.\n"
        f"Date limite : {case['date']}.",
    )
    if case["kind"] != "clarify":
        return [first]
    second = page(
        f"{programme} - {case['other']}",
        f"{SCHOOLS[case['other']]} ({case['other']}). Formation {programme}. Frais : {case['fee'] + 400} DT / 9 mois.",
    )
    return [first, second]


def texts(case: dict, language: str) -> tuple[str, str, list[tuple[str, str]]]:
    """Question, answer and earlier turns of a case in one language."""
    values = case | {
        "s": case["school"],
        "p": case["programme"],
        "cond": CONDITIONS[case["condition"]][language],
        "docs": ("، " if language in ("ar", "derja") else ", ").join(
            DOCUMENTS[language][i] for i in case["documents"]
        ),
    }
    question = QUESTIONS[case["kind"]][language].format(**values)
    answer = ANSWERS[case["kind"]][language].format(**values)
    history = []
    if case["kind"] == "followup":
        asked, replied = OPENING[language]
        history = [("user", asked.format(**values)), ("assistant", replied.format(**values))]
    return question, answer, history


def messages(case: dict, question: str, answer: str, history: list[tuple[str, str]]) -> list[dict]:
    """The exact shape the application sends and expects back."""
    grounded = case["kind"] not in ("missing", "clarify")
    cited = [1] if grounded else []
    reply = json.dumps(
        {"answer": answer, "citations": cited, "grounded": grounded}, ensure_ascii=False
    )
    turns = [{"role": r, "content": c} for r, c in history]
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        *turns,
        {"role": "user", "content": _question_turn(question, None, render_context(passages(case)))},
        {"role": "assistant", "content": reply},
    ]


def judge_cases(count: int = 20) -> list[dict]:
    """Sentences an excerpt supports, and traps: a changed value, another school, swapped amounts."""
    cases = []
    number = 9000  # apart from every training scenario
    done = 0
    while done < count:
        number += 1
        case = scenario(number)
        if case["kind"] not in ("fees", "admission", "deadline"):
            continue
        done += 1
        changed = case | {
            "fee": case["fee"] + 500,
            "condition": (case["condition"] + 1) % len(CONDITIONS),
            "date": case["date"][:-4] + "2029",
        }
        variants = [
            (True, "true", case),
            (False, "value", changed),
            (False, "school", case | {"school": case["other"]}),
        ]
        if case["kind"] == "fees":
            variants.append((False, "swap", case | {"fee": case["reg"], "reg": case["fee"]}))
        excerpt = render_context(passages(case))
        for language in ("fr", "en", "ar", "derja"):
            for supported, trap, source in variants:
                sentence = texts(source, language)[1].split(" [1]")[0]
                cases.append(
                    {
                        "language": language,
                        "trap": trap,
                        "claim": sentence,
                        "excerpts": excerpt,
                        "supported": supported,
                    }
                )
    return cases
